"""电脑端会话中枢：线程、审批、事件流。手机 App 通过 serve 访问这里。"""

from __future__ import annotations

import json
import queue
import secrets
import socket
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from lingshu.agent import Agent, AgentInterrupted
from lingshu.attachments import (
    build_message_content,
    content_to_text_only,
    normalize_attachment_refs,
    normalize_workspace_paths,
)
from lingshu.config import Settings
from lingshu.llm import LLMClient, LLMError, OpenAICompatClient, scripted_write_hello
from lingshu.pairing import PairingStore
from lingshu.projects import ProjectStore
from lingshu.prompts import SYSTEM_PROMPT
from lingshu.redact import redact_text
from lingshu.workspace_diff import collect_workspace_diff
from lingshu.workspace_git import collect_scoped_diff, git_mutate
from lingshu.workspace_fs import list_workspace, read_workspace_file, resolve_under
from lingshu.hub_phase2a import Phase2AMixin, apply_loaded_fields, enrich_thread_summary, persist_fields
from lingshu.hub_phase2b import (
    Phase2BMixin,
    apply_goal_loaded,
    enrich_goal_summary,
    goal_persist_fields,
)
from lingshu.skills import extract_skill_mentions, skills_context_block
from lingshu.terminal_pty import terminal_manager


PAIR_FREE_ATTEMPTS = 5
PAIR_MAX_BACKOFF = 300.0
MAX_MODEL_LEN = 200

# 三档审批语义；中间档「帮我批准」= 独立 AI 逐条审查（auto_review.py），兼容旧配置值 approve_for_me
APPROVAL_MODE_HELP = {
    "ask": "写入文件与高风险命令均需你批准",
    "approve_for_me": (
        "将由独立 AI 逐条审查高风险操作，低风险自动放行，存疑自动交你确认"
    ),
    "full": "不再询问确认，可执行允许范围内的文件与命令",
}


class PairLockedError(ValueError):
    """邀请码猜测过于频繁，暂时拒绝配对。"""


def local_ipv4() -> str:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


def _is_loopback_bind(host: str) -> bool:
    h = (host or "").strip().lower()
    if h.startswith("[") and h.endswith("]"):
        h = h[1:-1]
    return h in {"127.0.0.1", "::1", "localhost"}


def display_host_for_bind(bind_host: str) -> str:
    """二维码/连接信息用的 host：回环绑定时用 127.0.0.1，全网卡绑定时用局域网 IP。"""
    h = (bind_host or "").strip()
    if not h or h in {"0.0.0.0", "::"}:
        return local_ipv4()
    if _is_loopback_bind(h):
        return "127.0.0.1"
    return h


@dataclass
class HubEvent:
    id: int
    kind: str
    payload: dict[str, Any]
    ts: float = field(default_factory=time.time)

    def as_dict(self) -> dict[str, Any]:
        return {"id": self.id, "kind": self.kind, "ts": self.ts, "payload": self.payload}


@dataclass
class PendingApproval:
    id: str
    thread_id: str
    reason: str
    event: threading.Event = field(default_factory=threading.Event)
    allowed: bool = False


# 终态/控制状态：全局 SSE 队列满时也必须优先送达，绝不能静默丢掉。
_STATUS_CONTROL_VALUES = frozenset({"idle", "waiting_approval", "error"})


@dataclass
class ThreadStatusSubscriber:
    """全局会话状态 SSE 订阅者：serve 侧阻塞读 queue。"""

    # 加大容量：高频状态抖动时减少丢弃；控制态仍有强制入队兜底。
    queue: queue.Queue = field(default_factory=lambda: queue.Queue(maxsize=1024))
    closed: bool = False

    def close(self) -> None:
        self.closed = True
        try:
            self.queue.put_nowait(None)
        except queue.Full:
            pass


@dataclass
class QueuedMessage:
    id: str
    text: str
    attachments: list[str] = field(default_factory=list)
    workspace_paths: list[str] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "text": self.text,
            "attachments": list(self.attachments),
            "workspace_paths": list(self.workspace_paths),
            "created_at": self.created_at,
        }


@dataclass
class ThreadState:
    id: str
    title: str
    created_at: float
    status: str = "idle"
    agent: Agent | None = None
    events: list[HubEvent] = field(default_factory=list)
    seq: int = 0
    events_truncated: bool = False
    truncated_before_id: int = 0
    saved_messages: list[dict[str, Any]] | None = None
    lock: threading.Lock = field(default_factory=threading.Lock)
    waiters: list[threading.Event] = field(default_factory=list)
    cancel: threading.Event = field(default_factory=threading.Event)
    pinned: bool = False
    archived: bool = False
    unread: bool = False
    draft: dict[str, Any] | None = None
    queue: list[QueuedMessage] = field(default_factory=list)
    sidechat_messages: list[dict[str, Any]] = field(default_factory=list)
    sidechat_events: list[HubEvent] = field(default_factory=list)
    sidechat_seq: int = 0
    sidechat_waiters: list[threading.Event] = field(default_factory=list)
    sidechat_busy: bool = False
    # Phase 2A
    plan_mode: bool = False
    worktree_path: str = ""
    worktree_branch: str = ""
    workdir: str = ""
    repo_root: str = ""
    # Phase 2B
    goal: Any = None


def _atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        tmp.chmod(0o600)
    except OSError:
        pass
    tmp.replace(path)
    try:
        path.chmod(0o600)
    except OSError:
        pass


class LingshuHub(Phase2AMixin, Phase2BMixin):
    def __init__(
        self,
        settings: Settings,
        *,
        mock: bool = False,
        token: str | None = None,
        pairing: PairingStore | None = None,
        threads_path: Path | None = None,
        projects: ProjectStore | None = None,
    ) -> None:
        self.settings = settings
        self.mock = mock
        self.pairing = pairing or PairingStore()
        self._extra_tokens = [token] if token else []
        self.threads: dict[str, ThreadState] = {}
        self.approvals: dict[str, PendingApproval] = {}
        self._lock = threading.Lock()
        # 全局会话状态 SSE 订阅（手机端真后台推送）
        self._status_subscribers: list[ThreadStatusSubscriber] = []
        # 配对失败锁定按来源（如客户端 IP），避免一人输错锁死所有人
        self._pair_failures: dict[str, int] = {}
        self._pair_locked_until: dict[str, float] = {}
        self.threads_path = threads_path or (self.pairing.path.parent / "threads.json")
        self.ui_prefs_path = self.threads_path.parent / "ui_prefs.json"
        self.projects = projects or ProjectStore(path=self.pairing.path.parent / "projects.json")
        # 审批模式：ask / approve_for_me（对外「帮我批准」= 独立 AI 逐条审查） / full
        self.approval_mode = "ask"
        self.reasoning_effort = "medium"
        self.ui_theme = "light"
        self.default_terminal = ""
        self._load_ui_prefs()
        # 恢复上次工作目录（写入 ui_prefs，避免误用全局 projects.json 干扰测试）
        if self._ui_workdir and Path(self._ui_workdir).is_dir():
            self.settings.workdir = Path(self._ui_workdir).expanduser().resolve()
        if self.default_terminal:
            terminal_manager.default_shell = self.default_terminal
        # 启动时的工作目录作为手机端可切换范围的根（桌面可放宽）
        self.workdir_root = Path(settings.workdir).expanduser().resolve()
        self._load_threads()
        try:
            self.projects.touch(str(self.settings.workdir))
        except ValueError:
            pass
        self._init_phase2b()

    @property
    def invite(self) -> str:
        return self.pairing.invite

    @property
    def token(self) -> str:
        """兼容旧测试：显式传入的 token，否则为邀请码。"""
        return self._extra_tokens[0] if self._extra_tokens else self.pairing.invite

    def check_token(self, provided: str) -> bool:
        got = (provided or "").strip()
        if self.pairing.check_token(got):
            return True
        for token in self._extra_tokens:
            if token and len(token) == len(got) and secrets.compare_digest(token, got):
                return True
        return False

    def is_desktop_token(self, provided: str) -> bool:
        got = (provided or "").strip()
        desk = self.pairing.desktop_token
        return bool(desk and got and len(desk) == len(got) and secrets.compare_digest(desk, got))

    def pair_device(self, invite: str, name: str = "", *, source: str = "unknown") -> dict[str, Any]:
        key = (source or "unknown").strip() or "unknown"
        with self._lock:
            now = time.time()
            locked_until = self._pair_locked_until.get(key, 0.0)
            if now < locked_until:
                wait = int(locked_until - now) + 1
                raise PairLockedError(f"邀请码尝试过多，请 {wait} 秒后再试")
        try:
            device = self.pairing.redeem(invite, name)
        except ValueError:
            with self._lock:
                failures = self._pair_failures.get(key, 0) + 1
                self._pair_failures[key] = failures
                if failures >= PAIR_FREE_ATTEMPTS:
                    backoff = min(2 ** (failures - PAIR_FREE_ATTEMPTS), PAIR_MAX_BACKOFF)
                    self._pair_locked_until[key] = time.time() + backoff
            raise
        with self._lock:
            self._pair_failures.pop(key, None)
            self._pair_locked_until.pop(key, None)
        return {"device_id": device.id, "name": device.name, "token": device.token}

    def status(self) -> dict[str, Any]:
        return {
            "brand": "灵枢",
            "workdir": str(self.settings.workdir),
            "model": self.settings.model,
            "mock": self.mock,
            "base_url": self.settings.base_url,
            "has_api_key": self.mock or self.settings.has_api_key,
            "thread_count": len(self.threads),
            "device_count": len(self.pairing.devices),
            "host": local_ipv4(),
            "invite": self.invite,
            "phone_control_enabled": True,
            "auto_approve": self.approval_mode == "full",
            "approval_mode": self.approval_mode,
            "approval_mode_help": APPROVAL_MODE_HELP.get(self.approval_mode, ""),
            "reasoning_effort": self.reasoning_effort,
            "theme": self.ui_theme,
            "default_terminal": self.default_terminal or "",
            **self.phase2b_status_fields(),
        }

    def connection_info(self, *, port: int, bind_host: str = "0.0.0.0") -> dict[str, Any]:
        from lingshu.connection import connection_payload

        host = display_host_for_bind(bind_host)
        payload = connection_payload(
            host=host,
            port=port,
            invite=self.invite,
            workdir=str(self.settings.workdir),
            model=self.settings.model,
            device_count=len(self.pairing.devices),
            phone_enabled=True,
        )
        if _is_loopback_bind(bind_host):
            payload["hint"] = (
                "当前仅监听本机（127.0.0.1）。手机需 USB + phone-link（adb reverse）后扫码；"
                "局域网请用 --host 0.0.0.0 启动。"
            )
            payload["loopback_only"] = True
        else:
            payload["loopback_only"] = False
        return payload

    def set_workdir(self, workdir: str, *, from_desktop: bool = False) -> dict[str, Any]:
        path = Path(workdir).expanduser().resolve()
        if not path.is_dir():
            raise ValueError(f"工作目录不存在：{path}")
        if not from_desktop:
            # 手机端只能切到启动目录及其子目录，防止扩大到 / 或 /etc
            try:
                path.relative_to(self.workdir_root)
            except ValueError as exc:
                raise ValueError(
                    f"手机端只能在启动工作目录内切换（根：{self.workdir_root}）"
                ) from exc
        self.settings.workdir = path
        self._ui_workdir = str(path)
        self._persist_ui_prefs()
        # 保留历史消息，重建 Agent 时还原（避免切换目录后失忆）
        with self._lock:
            for state in self.threads.values():
                with state.lock:
                    if state.agent is not None:
                        state.saved_messages = list(state.agent.messages)
                    state.agent = None
        self._persist_threads()
        try:
            self.projects.touch(str(path))
        except ValueError:
            pass
        return self.status()

    def list_threads(self) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self.threads.values())
        return [self._thread_summary(t) for t in sorted(items, key=lambda x: x.created_at, reverse=True)]

    def subscribe_thread_status(self) -> ThreadStatusSubscriber:
        sub = ThreadStatusSubscriber()
        with self._lock:
            self._status_subscribers.append(sub)
        return sub

    def unsubscribe_thread_status(self, sub: ThreadStatusSubscriber) -> None:
        sub.close()
        with self._lock:
            self._status_subscribers = [s for s in self._status_subscribers if s is not sub]

    def _broadcast_thread_status(
        self,
        *,
        thread_id: str,
        title: str,
        status: str,
        prev_status: str | None,
        approval_id: str | None = None,
        reason: str | None = None,
    ) -> None:
        if prev_status is not None and prev_status == status:
            return
        payload: dict[str, Any] = {
            "thread_id": thread_id,
            "title": title,
            "status": status,
            "prev_status": prev_status,
            "updated_at": time.time(),
        }
        if approval_id:
            payload["approval_id"] = approval_id
        if reason:
            payload["summary"] = reason
        with self._lock:
            subs = list(self._status_subscribers)
        for sub in subs:
            if sub.closed:
                continue
            self._enqueue_status_payload(sub, payload)

    def _enqueue_status_payload(
        self, sub: "ThreadStatusSubscriber", payload: dict[str, Any]
    ) -> None:
        """入队状态推送；队列满时丢弃最旧事件，确保 idle/waiting_approval/error 必达。"""
        try:
            sub.queue.put_nowait(payload)
            return
        except queue.Full:
            pass
        is_control = str(payload.get("status") or "") in _STATUS_CONTROL_VALUES
        # 丢掉最旧一条后重试
        try:
            sub.queue.get_nowait()
        except queue.Empty:
            pass
        try:
            sub.queue.put_nowait(payload)
            return
        except queue.Full:
            pass
        if not is_control:
            return
        # 控制态：继续腾空直到放得下（最多清空一轮）
        for _ in range(64):
            try:
                sub.queue.get_nowait()
            except queue.Empty:
                break
            try:
                sub.queue.put_nowait(payload)
                return
            except queue.Full:
                continue

    def _emit_status(self, state: ThreadState, prev_status: str | None, **extra: Any) -> None:
        with state.lock:
            tid = state.id
            title = state.title
            status = state.status
        self._broadcast_thread_status(
            thread_id=tid,
            title=title,
            status=status,
            prev_status=prev_status,
            approval_id=extra.get("approval_id"),
            reason=extra.get("reason"),
        )

    # create_thread 由 Phase2AMixin 提供（支持 local/worktree）

    def get_thread(self, tid: str) -> dict[str, Any] | None:
        state = self._get(tid)
        if state is None:
            return None
        with state.lock:
            events = [e.as_dict() for e in state.events]
            summary = self._thread_summary(state)
            truncated = state.events_truncated
            truncated_before_id = state.truncated_before_id
        summary["events"] = events
        if truncated:
            summary["truncated"] = True
            summary["truncated_before_id"] = truncated_before_id
        with self._lock:
            pending = [a for a in self.approvals.values() if a.thread_id == tid and not a.event.is_set()]
        summary["approvals"] = [{"id": a.id, "reason": a.reason} for a in pending]
        return summary

    def events_after(self, tid: str, after: int) -> dict[str, Any] | None:
        state = self._get(tid)
        if state is None:
            return None
        with state.lock:
            return self._events_payload(state, after)

    def wait_events(self, tid: str, after: int, timeout: float = 25.0) -> dict[str, Any] | None:
        state = self._get(tid)
        if state is None:
            return None
        ready = threading.Event()
        with state.lock:
            payload = self._events_payload(state, after)
            if payload["events"]:
                return payload
            state.waiters.append(ready)
        ready.wait(timeout=timeout)
        with state.lock:
            if ready in state.waiters:
                state.waiters.remove(ready)
            return self._events_payload(state, after)

    @staticmethod
    def _events_payload(state: ThreadState, after: int) -> dict[str, Any]:
        events = [e.as_dict() for e in state.events if e.id > after]
        truncated = bool(state.events_truncated and after < state.truncated_before_id)
        payload: dict[str, Any] = {"events": events}
        if truncated:
            payload["truncated"] = True
            payload["truncated_before_id"] = state.truncated_before_id
        return payload

    def set_model(self, model: str) -> dict[str, Any]:
        model = model.strip()
        if not model:
            raise ValueError("model 不能为空")
        if len(model) > MAX_MODEL_LEN:
            raise ValueError(f"model 过长（最多 {MAX_MODEL_LEN} 字符）")
        self.settings.model = model
        with self._lock:
            for state in self.threads.values():
                with state.lock:
                    if state.agent is not None:
                        state.saved_messages = list(state.agent.messages)
                    state.agent = None
        self._persist_threads()
        return self.status()

    def desktop_bootstrap(self) -> dict[str, Any]:
        token = self.pairing.ensure_desktop_token()
        self.pairing._save()
        return {
            "brand": "灵枢",
            "token": token,
            "mode": "desktop",
            "workdir": str(self.settings.workdir),
            "model": self.settings.model,
            "mock": self.mock,
        }

    def workspace_diff(self, scope: str = "all", *, thread_id: str | None = None) -> dict[str, Any]:
        """电脑端/手机端共用：工作区按文件的改动 diff（含未跟踪）。"""
        wd = self.settings.workdir
        if thread_id:
            state = self._get(thread_id)
            if state is not None:
                wd = self._workdir_for(state)
        if scope in {None, "", "all"}:
            return collect_workspace_diff(wd)
        return collect_scoped_diff(wd, scope=str(scope))

    def workspace_git(
        self,
        *,
        action: str,
        paths: list[str] | None = None,
        hunk: str | None = None,
        thread_id: str | None = None,
    ) -> dict[str, Any]:
        wd = self.settings.workdir
        if thread_id:
            state = self._get(thread_id)
            if state is not None:
                wd = self._workdir_for(state)
        return git_mutate(wd, action=action, paths=list(paths or []), hunk=hunk)

    def list_projects(self) -> dict[str, Any]:
        return {"projects": self.projects.list(current=Path(self.settings.workdir))}

    def add_project(self, workdir: str) -> dict[str, Any]:
        projects = self.projects.touch(workdir)
        return {"projects": projects}

    def list_workspace_files(
        self, *, path: str = "", q: str = "", thread_id: str | None = None
    ) -> dict[str, Any]:
        wd = self.settings.workdir
        if thread_id:
            state = self._get(thread_id)
            if state is not None:
                wd = self._workdir_for(state)
        return list_workspace(wd, path=path, q=q)

    def read_workspace_file(self, path: str, *, thread_id: str | None = None) -> dict[str, Any]:
        wd = self.settings.workdir
        if thread_id:
            state = self._get(thread_id)
            if state is not None:
                wd = self._workdir_for(state)
        return read_workspace_file(wd, path)

    def run_terminal(self, command: str, *, thread_id: str | None = None) -> dict[str, Any]:
        """兼容旧单行终端；新 UI 请用 PTY 接口。仍保留无窗口 shell 执行。"""
        from lingshu.safety import inspect_shell
        from lingshu.tools.shell import _host_runner

        cmd = (command or "").strip()
        if not cmd:
            raise ValueError("command 不能为空")
        decision = inspect_shell(cmd)
        if not decision.allowed:
            raise ValueError(decision.reason)
        wd = Path(self.settings.workdir)
        if thread_id:
            state = self._get(thread_id)
            if state is not None:
                wd = self._workdir_for(state)
        code, stdout, stderr = _host_runner(cmd, wd, 60)
        return {
            "command": cmd,
            "exit_code": code,
            "stdout": (stdout or "")[:32_000],
            "stderr": (stderr or "")[:32_000],
            "cwd": str(wd),
        }

    def post_message(
        self,
        tid: str,
        text: str,
        *,
        attachments: Any = None,
        workspace_paths: Any = None,
    ) -> dict[str, Any]:
        text = (text or "").strip()
        # 斜杠：/plan 开启计划模式；/worktree 在当前仓新建 Worktree 会话（由 UI 主路径处理，此处兜底）
        if text.lower() in {"/plan", "/plan "} or text.lower().startswith("/plan "):
            self.set_plan_mode(tid, True)
            rest = text[5:].strip()
            if not rest:
                state = self._get(tid)
                if state is None:
                    raise KeyError(tid)
                self._push(state, "notice", {"text": "已进入计划模式。请描述目标，我将只读规划。"})
                return self._thread_summary(state)
            text = rest
        # /goal 斜杠命令（启动 / 暂停 / 继续 / 编辑 / 清除）
        if text.lower().startswith("/goal"):
            try:
                handled = self.maybe_handle_goal_slash(tid, text)
            except ValueError as exc:
                raise ValueError(str(exc)) from exc
            if handled is not None:
                return self._thread_summary(self._get(tid))  # type: ignore[arg-type]
        att_ids = normalize_attachment_refs(attachments)
        ws_paths = normalize_workspace_paths(workspace_paths)
        state = self._get(tid)
        if state is None:
            raise KeyError(tid)
        wd = self._workdir_for(state)
        # 校验工作区路径（越界 → ValueError → 400）
        for rel in ws_paths:
            path = resolve_under(wd, rel)
            if not path.exists():
                raise ValueError(f"工作区路径不存在：{rel}")
        if not text and not att_ids and not ws_paths:
            raise ValueError("消息不能为空")
        if not self.mock and not self.settings.has_api_key:
            raise ValueError("电脑端尚未配置 API Key")
        title_src = text
        if not title_src and ws_paths:
            title_src = f"@{ws_paths[0]}"
        if not title_src and att_ids:
            title_src = "附件"
        with state.lock:
            if state.title in {"新会话", ""}:
                state.title = (title_src or "新会话")[:40]
            busy = state.status in {"running", "waiting_approval"}
            prev_status = state.status
            if busy:
                item = QueuedMessage(
                    id=uuid.uuid4().hex[:10],
                    text=text,
                    attachments=list(att_ids),
                    workspace_paths=list(ws_paths),
                )
                state.queue.append(item)
                queued = item
            else:
                state.cancel.clear()
                state.status = "running"
                queued = None
        self._persist_threads()
        if queued is not None:
            self._push(state, "queued", queued.as_dict())
            self._push(state, "queue_updated", {"queue": [q.as_dict() for q in list(state.queue)]})
            return self._thread_summary(state)
        self._emit_status(state, prev_status)
        worker = threading.Thread(
            target=self._run_ask,
            args=(state, text, att_ids, ws_paths),
            daemon=True,
        )
        worker.start()
        return self._thread_summary(state)

    def interrupt_thread(self, tid: str) -> dict[str, Any]:
        """中断正在运行（或等待审批）的任务；会话回到空闲，可继续发指令。"""
        state = self._get(tid)
        if state is None:
            raise KeyError(tid)
        with state.lock:
            if state.status not in {"running", "waiting_approval"}:
                raise RuntimeError("当前没有正在运行的任务")
            state.cancel.set()
        # 若卡在审批上：按拒绝处理，让 confirm 返回，随后 Agent 检查 cancel
        with self._lock:
            pending = [
                a for a in self.approvals.values() if a.thread_id == tid and not a.event.is_set()
            ]
        for approval in pending:
            approval.allowed = False
            approval.event.set()
        return self._thread_summary(state)

    def resolve_approval(self, approval_id: str, allow: bool) -> dict[str, Any]:
        with self._lock:
            pending = self.approvals.get(approval_id)
        if pending is None:
            raise KeyError(approval_id)
        pending.allowed = bool(allow)
        pending.event.set()
        return {"id": pending.id, "allowed": pending.allowed}

    def _run_ask(
        self,
        state: ThreadState,
        text: str,
        attachment_ids: list[str] | None = None,
        workspace_paths: list[str] | None = None,
    ) -> None:
        try:
            agent = self._agent_for(state)
            wd = self._workdir_for(state)
            # $skill 显式调用注入
            mentions = extract_skill_mentions(text)
            if mentions and agent.messages and agent.messages[0].get("role") == "system":
                block = skills_context_block(wd, explicit=mentions)
                if block:
                    content = str(agent.messages[0].get("content") or "")
                    agent.messages[0]["content"] = content + "\n\n" + block
            att_ids = list(attachment_ids or [])
            ws_paths = list(workspace_paths or [])
            result_text = ""
            if att_ids or ws_paths:
                model_content, att_metas, ws_ok = build_message_content(
                    text,
                    workdir=wd,
                    attachment_ids=att_ids,
                    workspace_paths=ws_paths,
                )
                event_extra: dict[str, Any] = {}
                if att_metas:
                    event_extra["attachments"] = att_metas
                if ws_ok:
                    event_extra["workspace_paths"] = ws_ok
                ask_result = agent.ask(
                    text,
                    model_content=model_content,
                    display_text=text,
                    event_extra=event_extra or None,
                )
                result_text = ask_result.text if ask_result else ""
            else:
                ask_result = agent.ask(text)
                result_text = ask_result.text if ask_result else ""
            self.maybe_emit_plan_actions(state, result_text)
            with state.lock:
                prev_status = state.status
                state.status = "idle"
                state.cancel.clear()
                if state.agent is not None:
                    state.saved_messages = list(state.agent.messages)
            self._emit_status(state, prev_status)
            self._push(state, "done", {"ok": True})
            self._advance_goal_after_ask(state, result_text=result_text, failed=False)
        except AgentInterrupted:
            with state.lock:
                prev_status = state.status
                state.status = "idle"
                state.cancel.clear()
                if state.agent is not None:
                    state.saved_messages = list(state.agent.messages)
            self._emit_status(state, prev_status)
            self._push(state, "interrupted", {"ok": True, "message": "任务已中断"})
        except LLMError as exc:
            with state.lock:
                prev_status = state.status
                state.status = "error"
                state.cancel.clear()
            self._emit_status(state, prev_status)
            self._push(state, "error", {"message": str(exc)})
            self._advance_goal_after_ask(state, result_text=str(exc), failed=True)
        except Exception as exc:
            with state.lock:
                prev_status = state.status
                state.status = "error"
                state.cancel.clear()
            self._emit_status(state, prev_status)
            self._push(state, "error", {"message": redact_text(str(exc))})
            self._advance_goal_after_ask(state, result_text=redact_text(str(exc)), failed=True)
        finally:
            self._drain_queue(state)

    def _drain_queue(self, state: ThreadState) -> None:
        """当前轮结束后按顺序执行排队消息。"""
        next_item: QueuedMessage | None = None
        with state.lock:
            if state.cancel.is_set():
                return
            if state.status not in {"idle", "error"}:
                return
            if not state.queue:
                return
            next_item = state.queue.pop(0)
            prev_status = state.status
            state.cancel.clear()
            state.status = "running"
        if next_item is None:
            return
        self._persist_threads()
        self._emit_status(state, prev_status)
        self._push(state, "queue_updated", {"queue": [q.as_dict() for q in list(state.queue)]})
        worker = threading.Thread(
            target=self._run_ask,
            args=(state, next_item.text, list(next_item.attachments), list(next_item.workspace_paths)),
            daemon=True,
        )
        worker.start()

    def set_theme(self, theme: str) -> dict[str, Any]:
        theme = (theme or "").strip().lower()
        if theme not in {"light", "dark", "system"}:
            raise ValueError("theme 必须是 light / dark / system")
        self.ui_theme = theme
        self._persist_ui_prefs()
        return self.status()

    def _load_ui_prefs(self) -> None:
        self._ui_workdir = ""
        path = self.ui_prefs_path
        if not path.is_file():
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(data, dict):
            return
        theme = str(data.get("theme") or "").strip().lower()
        if theme in {"light", "dark", "system"}:
            self.ui_theme = theme
        workdir = str(data.get("workdir") or "").strip()
        if workdir:
            self._ui_workdir = workdir
        term = str(data.get("default_terminal") or "").strip()
        if term:
            self.default_terminal = term

    def _persist_ui_prefs(self) -> None:
        try:
            payload = {
                "theme": self.ui_theme,
                "workdir": self._ui_workdir or str(self.settings.workdir),
                "default_terminal": self.default_terminal or "",
            }
            if hasattr(self, "_persist_phase2b_prefs_fields"):
                payload.update(self._persist_phase2b_prefs_fields())
            _atomic_write_json(self.ui_prefs_path, payload)
        except OSError:
            pass

    def update_thread(self, tid: str, **fields: Any) -> dict[str, Any]:
        state = self._get(tid)
        if state is None:
            raise KeyError(tid)
        with state.lock:
            if "title" in fields and fields["title"] is not None:
                title = str(fields["title"]).strip() or state.title
                state.title = title[:80]
            if "pinned" in fields and fields["pinned"] is not None:
                state.pinned = bool(fields["pinned"])
            if "archived" in fields and fields["archived"] is not None:
                state.archived = bool(fields["archived"])
            if "unread" in fields and fields["unread"] is not None:
                state.unread = bool(fields["unread"])
            if "draft" in fields:
                draft = fields["draft"]
                if draft is None:
                    state.draft = None
                elif isinstance(draft, dict):
                    text = str(draft.get("text") or "")
                    atts = draft.get("attachments") if isinstance(draft.get("attachments"), list) else []
                    paths = (
                        draft.get("workspace_paths")
                        if isinstance(draft.get("workspace_paths"), list)
                        else []
                    )
                    # 空草稿不占空间
                    if not text.strip() and not atts and not paths:
                        state.draft = None
                    else:
                        state.draft = {
                            "text": text,
                            "attachments": atts[:20],
                            "workspace_paths": [str(p) for p in paths[:20]],
                        }
                else:
                    raise ValueError("draft 必须是对象或 null")
        self._persist_threads()
        return self._thread_summary(state)

    def update_queue_item(self, tid: str, qid: str, *, text: str) -> dict[str, Any]:
        state = self._get(tid)
        if state is None:
            raise KeyError(tid)
        with state.lock:
            for item in state.queue:
                if item.id == qid:
                    item.text = (text or "").strip()
                    break
            else:
                raise KeyError(qid)
            queue = [q.as_dict() for q in state.queue]
        self._persist_threads()
        self._push(state, "queue_updated", {"queue": queue})
        return {"queue": queue}

    def delete_queue_item(self, tid: str, qid: str) -> dict[str, Any]:
        state = self._get(tid)
        if state is None:
            raise KeyError(tid)
        with state.lock:
            before = len(state.queue)
            state.queue = [q for q in state.queue if q.id != qid]
            if len(state.queue) == before:
                raise KeyError(qid)
            queue = [q.as_dict() for q in state.queue]
        self._persist_threads()
        self._push(state, "queue_updated", {"queue": queue})
        return {"queue": queue}

    def steer_queue_item(self, tid: str, qid: str) -> dict[str, Any]:
        """立即引导：将排队项移到队首（当前轮结束后优先执行）。"""
        state = self._get(tid)
        if state is None:
            raise KeyError(tid)
        with state.lock:
            idx = next((i for i, q in enumerate(state.queue) if q.id == qid), -1)
            if idx < 0:
                raise KeyError(qid)
            item = state.queue.pop(idx)
            state.queue.insert(0, item)
            queue = [q.as_dict() for q in state.queue]
        self._persist_threads()
        self._push(state, "queue_updated", {"queue": queue})
        return {"queue": queue}

    def _agent_for(self, state: ThreadState) -> Agent:
        if state.agent is None:
            llm: LLMClient = scripted_write_hello() if self.mock else OpenAICompatClient(self.settings)

            def confirm(reason: str) -> bool:
                return self._confirm_with_auto_review(state, reason)

            def on_event(kind: str, payload: dict[str, Any]) -> None:
                self._push(state, kind, payload)

            def should_cancel() -> bool:
                return state.cancel.is_set()

            # 为会话构造带正确 workdir 的 settings 视图
            wd = self._workdir_for(state)
            settings = Settings(
                api_key=self.settings.api_key,
                base_url=self.settings.base_url,
                model=self.settings.model,
                workdir=wd,
                confirm_shell=self.settings.confirm_shell,
                save_sessions=self.settings.save_sessions,
                max_iterations=self.settings.max_iterations,
                config_path=self.settings.config_path,
            )
            state.agent = Agent(
                settings,
                llm,
                confirm=confirm,
                auto_approve=self.approval_mode == "full",
                on_event=on_event,
                should_cancel=should_cancel,
            )
            state.agent.ctx.confirm_writes = self.approval_mode == "ask"
            # 切换工作目录/模型或重启后：还原历史消息，并刷新 system 中的 workdir
            if state.saved_messages:
                restored = list(state.saved_messages)
                if restored and restored[0].get("role") == "system":
                    restored[0] = {
                        "role": "system",
                        "content": SYSTEM_PROMPT.format(workdir=str(wd)),
                    }
                    state.agent.messages = restored
                else:
                    state.agent.messages.extend(restored)
                state.saved_messages = None
            else:
                # 无快照时从事件粗略重建对话（重启恢复）
                rebuilt = self._messages_from_events(state)
                if rebuilt:
                    state.agent.messages = rebuilt
            self.prepare_agent_phase2a(state)
            self.prepare_agent_phase2b(state)
        else:
            # 复用已有 Agent 时仍绑定当前会话的中断标志与审批模式
            state.agent.should_cancel = lambda: state.cancel.is_set()
            state.agent.ctx.auto_approve = self.approval_mode == "full"
            state.agent.ctx.confirm_writes = self.approval_mode == "ask"
            state.agent.ctx.confirm = lambda reason: self._confirm_with_auto_review(state, reason)
            self.prepare_agent_phase2a(state)
            self.prepare_agent_phase2b(state)
        return state.agent

    def set_auto_approve(self, enabled: bool) -> dict[str, Any]:
        return self.set_approval_mode("full" if enabled else "ask")

    def set_approval_mode(self, mode: str) -> dict[str, Any]:
        """设置审批档位。

        - ask（请求批准）：confirm_writes=True，auto_approve=False
        - approve_for_me（帮我批准）：confirm_writes=False，auto_approve=False
          高风险动作先走独立 AI 审查（auto_review.py）；approve 放行，block/异常 fail-closed 交人审
        - full（完全访问）：auto_approve=True（全部自动放行）
        """
        mode = (mode or "").strip()
        # 兼容旧别名
        if mode in {"帮我批准", "auto_review"}:
            mode = "approve_for_me"
        if mode not in {"ask", "approve_for_me", "full"}:
            raise ValueError("approval_mode 必须是 ask / approve_for_me / full")
        self.approval_mode = mode
        with self._lock:
            for state in self.threads.values():
                if state.agent is not None:
                    state.agent.ctx.auto_approve = mode == "full"
                    state.agent.ctx.confirm_writes = mode == "ask"
        self._persist_ui_prefs()
        return self.status()

    def set_reasoning_effort(self, effort: str) -> dict[str, Any]:
        effort = (effort or "").strip().lower()
        if effort not in {"low", "medium", "high", "xhigh", "minimal", "instant"}:
            raise ValueError("reasoning_effort 无效")
        self.reasoning_effort = effort
        return self.status()

    def _messages_from_events(self, state: ThreadState) -> list[dict[str, Any]] | None:
        msgs: list[dict[str, Any]] = [
            {"role": "system", "content": SYSTEM_PROMPT.format(workdir=str(self.settings.workdir))}
        ]
        found = False
        with state.lock:
            events = list(state.events)
        for ev in events:
            if ev.kind == "user":
                payload = ev.payload or {}
                text = str(payload.get("text") or "")
                att_raw = payload.get("attachments") or []
                ws_raw = payload.get("workspace_paths") or []
                att_ids: list[str] = []
                if isinstance(att_raw, list):
                    for item in att_raw:
                        if isinstance(item, dict) and item.get("id"):
                            att_ids.append(str(item["id"]))
                        elif isinstance(item, str) and item.strip():
                            att_ids.append(item.strip())
                ws_paths = [str(p) for p in ws_raw] if isinstance(ws_raw, list) else []
                if att_ids or ws_paths:
                    try:
                        content, _, _ = build_message_content(
                            text,
                            workdir=Path(self.settings.workdir),
                            attachment_ids=att_ids,
                            workspace_paths=ws_paths,
                        )
                        # 重启重建：图片改为纯文本占位，避免把巨大 base64 塞进历史
                        if isinstance(content, list):
                            content = content_to_text_only(content)
                        msgs.append({"role": "user", "content": content})
                        found = True
                    except Exception:
                        # 附件丢失时至少保留展示文本与路径说明
                        fallback = text
                        if ws_paths:
                            fallback = (fallback + "\n" if fallback else "") + "\n".join(
                                f"@{p}" for p in ws_paths
                            )
                        if att_ids:
                            fallback = (fallback + "\n" if fallback else "") + (
                                f"[附件 {len(att_ids)} 个，重启后未能完整还原]"
                            )
                        if fallback:
                            msgs.append({"role": "user", "content": fallback})
                            found = True
                elif text:
                    msgs.append({"role": "user", "content": text})
                    found = True
            elif ev.kind == "assistant":
                text = str((ev.payload or {}).get("text") or "")
                if text:
                    msgs.append({"role": "assistant", "content": text})
                    found = True
        return msgs if found else None

    def _confirm_human(self, state: ThreadState, reason: str) -> bool:
        """常规人审卡片（亦作为自动审查 fail-closed 回落）。"""
        if state.cancel.is_set():
            return False
        pending = PendingApproval(id=uuid.uuid4().hex[:10], thread_id=state.id, reason=reason)
        with self._lock:
            self.approvals[pending.id] = pending
        with state.lock:
            prev_status = state.status
            state.status = "waiting_approval"
        self._persist_threads()
        self._emit_status(
            state,
            prev_status,
            approval_id=pending.id,
            reason=reason,
        )
        self._push(state, "approval", {"id": pending.id, "reason": reason})
        # 分段等待，便于中断时尽快返回
        deadline = time.time() + 300
        while time.time() < deadline:
            if state.cancel.is_set():
                pending.allowed = False
                pending.event.set()
                break
            if pending.event.wait(timeout=0.5):
                break
        with self._lock:
            self.approvals.pop(pending.id, None)
        with state.lock:
            prev_status = state.status
            if state.cancel.is_set():
                # 中断路径由 _run_ask 置 idle；此处保持 running 直到 Agent 抛出
                state.status = "running"
            else:
                state.status = "running"
        self._emit_status(state, prev_status)
        allowed = bool(pending.event.is_set() and pending.allowed and not state.cancel.is_set())
        self._push(state, "approval_resolved", {"id": pending.id, "allowed": allowed})
        return allowed

    def _confirm(self, state: ThreadState, reason: str) -> bool:
        return self._confirm_with_auto_review(state, reason)

    def _push(self, state: ThreadState, kind: str, payload: dict[str, Any]) -> None:
        with state.lock:
            state.seq += 1
            event = HubEvent(id=state.seq, kind=kind, payload=payload)
            state.events.append(event)
            if len(state.events) > 500:
                dropped = state.events[:-400]
                state.events = state.events[-400:]
                state.events_truncated = True
                state.truncated_before_id = max(state.truncated_before_id, dropped[-1].id if dropped else 0)
            waiters = list(state.waiters)
            state.waiters.clear()
        for waiter in waiters:
            waiter.set()
        self._persist_threads()

    def _get(self, tid: str) -> ThreadState | None:
        with self._lock:
            return self.threads.get(tid)

    def _persist_threads(self) -> None:
        with self._lock:
            items = list(self.threads.values())
        serializable = []
        for state in items:
            with state.lock:
                # 文件保存真实状态；加载（重启）时再把未完成的 running/waiting_approval 转成 error
                serializable.append(
                    {
                        "id": state.id,
                        "title": state.title,
                        "created_at": state.created_at,
                        "status": state.status,
                        "seq": state.seq,
                        "events_truncated": state.events_truncated,
                        "truncated_before_id": state.truncated_before_id,
                        "events": [e.as_dict() for e in state.events],
                        "saved_messages": state.saved_messages
                        or (list(state.agent.messages) if state.agent is not None else None),
                        "pinned": bool(state.pinned),
                        "archived": bool(state.archived),
                        "unread": bool(state.unread),
                        "draft": state.draft,
                        "queue": [q.as_dict() for q in state.queue],
                        "sidechat_messages": list(state.sidechat_messages),
                        "sidechat_events": [e.as_dict() for e in state.sidechat_events[-200:]],
                        "sidechat_seq": state.sidechat_seq,
                        **persist_fields(state),
                        **goal_persist_fields(state),
                    }
                )
        try:
            _atomic_write_json(self.threads_path, {"threads": serializable})
        except OSError:
            pass

    def _load_threads(self) -> None:
        path = self.threads_path
        if not path.is_file():
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        raw = data.get("threads") if isinstance(data, dict) else None
        if not isinstance(raw, list):
            return
        loaded: dict[str, ThreadState] = {}
        for item in raw:
            if not isinstance(item, dict):
                continue
            tid = str(item.get("id") or "").strip()
            if not tid:
                continue
            events: list[HubEvent] = []
            for ev in item.get("events") or []:
                if not isinstance(ev, dict):
                    continue
                try:
                    events.append(
                        HubEvent(
                            id=int(ev.get("id") or 0),
                            kind=str(ev.get("kind") or ""),
                            payload=ev.get("payload") if isinstance(ev.get("payload"), dict) else {},
                            ts=float(ev.get("ts") or time.time()),
                        )
                    )
                except (TypeError, ValueError):
                    continue
            status = str(item.get("status") or "idle")
            if status in {"running", "waiting_approval"}:
                status = "error"
            saved = item.get("saved_messages")
            if saved is not None and not isinstance(saved, list):
                saved = None
            queue_items: list[QueuedMessage] = []
            for q in item.get("queue") or []:
                if not isinstance(q, dict):
                    continue
                qid = str(q.get("id") or "").strip()
                if not qid:
                    continue
                queue_items.append(
                    QueuedMessage(
                        id=qid,
                        text=str(q.get("text") or ""),
                        attachments=[str(x) for x in (q.get("attachments") or []) if str(x).strip()],
                        workspace_paths=[str(x) for x in (q.get("workspace_paths") or []) if str(x).strip()],
                        created_at=float(q.get("created_at") or time.time()),
                    )
                )
            side_events: list[HubEvent] = []
            for ev in item.get("sidechat_events") or []:
                if not isinstance(ev, dict):
                    continue
                try:
                    side_events.append(
                        HubEvent(
                            id=int(ev.get("id") or 0),
                            kind=str(ev.get("kind") or ""),
                            payload=ev.get("payload") if isinstance(ev.get("payload"), dict) else {},
                            ts=float(ev.get("ts") or time.time()),
                        )
                    )
                except (TypeError, ValueError):
                    continue
            side_msgs = item.get("sidechat_messages")
            if not isinstance(side_msgs, list):
                side_msgs = []
            draft_raw = item.get("draft")
            draft = draft_raw if isinstance(draft_raw, dict) else None
            state = ThreadState(
                id=tid,
                title=str(item.get("title") or "会话"),
                created_at=float(item.get("created_at") or time.time()),
                status=status,
                events=events,
                seq=int(item.get("seq") or (events[-1].id if events else 0)),
                events_truncated=bool(item.get("events_truncated")),
                truncated_before_id=int(item.get("truncated_before_id") or 0),
                saved_messages=saved,
                pinned=bool(item.get("pinned")),
                archived=bool(item.get("archived")),
                unread=bool(item.get("unread")),
                draft=draft,
                queue=queue_items,
                sidechat_messages=[m for m in side_msgs if isinstance(m, dict)],
                sidechat_events=side_events,
                sidechat_seq=int(item.get("sidechat_seq") or (side_events[-1].id if side_events else 0)),
            )
            apply_loaded_fields(state, item)
            apply_goal_loaded(state, item)
            loaded[tid] = state
        with self._lock:
            self.threads = loaded

    @staticmethod
    def _thread_summary(state: ThreadState) -> dict[str, Any]:
        # 调用方负责在需要一致性时持有 state.lock；此处不再加锁，避免嵌套死锁。
        summary = {
            "id": state.id,
            "title": state.title,
            "status": state.status,
            "created_at": state.created_at,
            "event_count": state.seq,
            "pinned": bool(state.pinned),
            "archived": bool(state.archived),
            "unread": bool(state.unread),
            "draft": state.draft,
            "queue": [q.as_dict() for q in state.queue],
        }
        summary = enrich_thread_summary(state, summary)
        return enrich_goal_summary(state, summary)

    def get_sidechat(self, tid: str) -> dict[str, Any] | None:
        state = self._get(tid)
        if state is None:
            return None
        with state.lock:
            return {
                "messages": list(state.sidechat_messages),
                "last_id": state.sidechat_seq,
            }

    def wait_sidechat_events(self, tid: str, after: int, timeout: float = 25.0) -> dict[str, Any] | None:
        state = self._get(tid)
        if state is None:
            return None
        ready = threading.Event()
        with state.lock:
            events = [e.as_dict() for e in state.sidechat_events if e.id > after]
            if events:
                return {"events": events}
            state.sidechat_waiters.append(ready)
        ready.wait(timeout=timeout)
        with state.lock:
            if ready in state.sidechat_waiters:
                state.sidechat_waiters.remove(ready)
            events = [e.as_dict() for e in state.sidechat_events if e.id > after]
            return {"events": events}

    def clear_sidechat(self, tid: str) -> dict[str, Any]:
        state = self._get(tid)
        if state is None:
            raise KeyError(tid)
        with state.lock:
            state.sidechat_messages = []
            state.sidechat_events = []
            state.sidechat_seq = 0
        self._persist_threads()
        return {"ok": True}

    def post_sidechat(self, tid: str, text: str) -> dict[str, Any]:
        text = (text or "").strip()
        if not text:
            raise ValueError("消息不能为空")
        if not self.mock and not self.settings.has_api_key:
            raise ValueError("电脑端尚未配置 API Key")
        state = self._get(tid)
        if state is None:
            raise KeyError(tid)
        with state.lock:
            if state.sidechat_busy:
                raise RuntimeError("侧边聊天正在回复，请稍候")
            state.sidechat_busy = True
            state.sidechat_messages.append({"role": "user", "text": text})
        self._sidechat_push(state, "user", {"text": text})
        self._persist_threads()
        worker = threading.Thread(target=self._run_sidechat, args=(state, text), daemon=True)
        worker.start()
        return self.get_sidechat(tid) or {"messages": [], "last_id": 0}

    def _sidechat_push(self, state: ThreadState, kind: str, payload: dict[str, Any]) -> None:
        with state.lock:
            state.sidechat_seq += 1
            event = HubEvent(id=state.sidechat_seq, kind=kind, payload=payload)
            state.sidechat_events.append(event)
            if len(state.sidechat_events) > 300:
                state.sidechat_events = state.sidechat_events[-200:]
            waiters = list(state.sidechat_waiters)
            state.sidechat_waiters.clear()
        for w in waiters:
            w.set()

    def _run_sidechat(self, state: ThreadState, text: str) -> None:
        try:
            context = self._sidechat_context(state)
            system = (
                "你是灵枢侧边聊天助手。下面提供主会话的只读上下文摘要，仅供参考。"
                "请回答用户问题，不要声称你能修改主会话或执行工具。"
                f"\n\n主会话上下文：\n{context}"
            )
            messages = [
                {"role": "system", "content": system},
                *[{"role": m["role"], "content": m.get("text") or m.get("content") or ""} for m in state.sidechat_messages[:-1] if m.get("role") in {"user", "assistant"}],
                {"role": "user", "content": text},
            ]
            if self.mock:
                reply = f"（侧边聊天 mock）已收到：{text}"
                self._sidechat_push(state, "delta", {"text": reply})
            else:
                llm = OpenAICompatClient(self.settings)
                chunks: list[str] = []

                def on_text(delta: str) -> None:
                    chunks.append(delta)
                    self._sidechat_push(state, "delta", {"text": delta})

                result = llm.chat(messages, tools=None, on_text=on_text)
                reply = (result.content or "".join(chunks)).strip() or "（无回复）"
            with state.lock:
                state.sidechat_messages.append({"role": "assistant", "text": reply})
            self._sidechat_push(state, "assistant", {"text": reply})
        except Exception as exc:
            self._sidechat_push(state, "error", {"message": redact_text(str(exc))})
        finally:
            with state.lock:
                state.sidechat_busy = False
            self._persist_threads()

    def _sidechat_context(self, state: ThreadState, *, limit: int = 12) -> str:
        lines: list[str] = []
        with state.lock:
            events = list(state.events)
        for ev in events:
            if ev.kind not in {"user", "assistant"}:
                continue
            role = "用户" if ev.kind == "user" else "助手"
            body = str((ev.payload or {}).get("text") or "")[:800]
            if body:
                lines.append(f"{role}: {body}")
        return "\n".join(lines[-limit:]) if lines else "（主会话暂无文本上下文）"
