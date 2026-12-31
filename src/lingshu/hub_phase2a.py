"""Phase 2A：挂到 LingshuHub 的终端 / 计划模式 / Worktree / Skills·MCP·插件 API。"""

from __future__ import annotations

import base64
import json
import queue
import threading
import time
import uuid
from pathlib import Path
from typing import Any, TYPE_CHECKING

from lingshu import mcp_client, plugins, skills, worktree
from lingshu.plan_mode import looks_like_plan_output
from lingshu.prompts import SYSTEM_PROMPT
from lingshu.redact import redact_text
from lingshu.terminal_pty import detect_shells, terminal_manager
from lingshu.tools.base import ToolSpec, err, ok

if TYPE_CHECKING:
    from lingshu.hub import LingshuHub, ThreadState


def thread_workdir(hub: "LingshuHub", state: "ThreadState") -> Path:
    wt = getattr(state, "worktree_path", "") or ""
    if wt:
        p = Path(wt).expanduser()
        if p.is_dir():
            return p.resolve()
    return Path(hub.settings.workdir).expanduser().resolve()


def enrich_thread_summary(state: "ThreadState", summary: dict[str, Any]) -> dict[str, Any]:
    summary["plan_mode"] = bool(getattr(state, "plan_mode", False))
    summary["worktree"] = bool(getattr(state, "worktree_path", ""))
    summary["worktree_path"] = getattr(state, "worktree_path", "") or ""
    summary["worktree_branch"] = getattr(state, "worktree_branch", "") or ""
    summary["workdir"] = getattr(state, "workdir", "") or ""
    return summary


def persist_fields(state: "ThreadState") -> dict[str, Any]:
    return {
        "plan_mode": bool(getattr(state, "plan_mode", False)),
        "worktree_path": getattr(state, "worktree_path", "") or "",
        "worktree_branch": getattr(state, "worktree_branch", "") or "",
        "workdir": getattr(state, "workdir", "") or "",
        "repo_root": getattr(state, "repo_root", "") or "",
    }


def apply_loaded_fields(state: "ThreadState", item: dict[str, Any]) -> None:
    state.plan_mode = bool(item.get("plan_mode"))
    state.worktree_path = str(item.get("worktree_path") or "")
    state.worktree_branch = str(item.get("worktree_branch") or "")
    state.workdir = str(item.get("workdir") or "")
    state.repo_root = str(item.get("repo_root") or "")


class Phase2AMixin:
    """混入 LingshuHub。"""

    # --- workdir helpers ---
    def _workdir_for(self, state: "ThreadState") -> Path:
        return thread_workdir(self, state)  # type: ignore[arg-type]

    def create_thread(
        self,
        title: str = "",
        *,
        mode: str = "local",
        run_setup: bool = True,
    ) -> dict[str, Any]:
        tid = uuid.uuid4().hex[:12]
        state = self._new_thread_state(tid, title)  # type: ignore[attr-defined]
        mode = (mode or "local").strip().lower()
        if mode in {"worktree", "wt"}:
            root = Path(self.settings.workdir).expanduser().resolve()  # type: ignore[attr-defined]
            if not worktree.is_git_repo(root):
                raise ValueError("需 Git 仓库才能创建 Worktree 会话")
            info = worktree.create_worktree(root, tid[:8], run_setup=run_setup)
            state.worktree_path = info["path"]
            state.worktree_branch = info["branch"]
            state.workdir = info["path"]
            state.repo_root = info["repo_root"]
            if not title:
                state.title = f"Worktree · {info['branch']}"
        else:
            state.workdir = str(Path(self.settings.workdir).expanduser().resolve())  # type: ignore[attr-defined]
            state.repo_root = str(worktree.git_toplevel(Path(state.workdir)) or state.workdir)
        with self._lock:  # type: ignore[attr-defined]
            self.threads[tid] = state  # type: ignore[attr-defined]
        self._persist_threads()  # type: ignore[attr-defined]
        return self._thread_summary(state)  # type: ignore[attr-defined]

    def _new_thread_state(self, tid: str, title: str):
        from lingshu.hub import ThreadState

        return ThreadState(
            id=tid,
            title=(title or "新会话").strip() or "新会话",
            created_at=time.time(),
        )

    # --- plan mode ---
    def set_plan_mode(self, tid: str, enabled: bool) -> dict[str, Any]:
        state = self._get(tid)  # type: ignore[attr-defined]
        if state is None:
            raise KeyError(tid)
        with state.lock:
            state.plan_mode = bool(enabled)
            agent = state.agent
        if agent is not None:
            agent.set_plan_mode(bool(enabled))
        self._persist_threads()  # type: ignore[attr-defined]
        self._push(state, "plan_mode", {"enabled": bool(enabled)})  # type: ignore[attr-defined]
        return self._thread_summary(state)  # type: ignore[attr-defined]

    def plan_action(self, tid: str, action: str) -> dict[str, Any]:
        action = (action or "").strip()
        state = self._get(tid)  # type: ignore[attr-defined]
        if state is None:
            raise KeyError(tid)
        if action == "revise":
            # 留在计划模式
            self.set_plan_mode(tid, True)
            self._push(state, "notice", {"text": "继续修改计划：请说明要调整的部分。"})  # type: ignore[attr-defined]
            return self._thread_summary(state)  # type: ignore[attr-defined]
        if action in {"approve_execute", "approve", "execute"}:
            self.set_plan_mode(tid, False)
            self._push(state, "notice", {"text": "已批准计划，退出计划模式并开始执行。"})  # type: ignore[attr-defined]
            # 触发按计划实施
            return self.post_message(tid, "请按刚才批准的计划开始实施改动。")  # type: ignore[attr-defined]
        raise ValueError("action 必须是 approve_execute 或 revise")

    def maybe_emit_plan_actions(self, state: "ThreadState", text: str) -> None:
        if getattr(state, "plan_mode", False) and looks_like_plan_output(text):
            self._push(  # type: ignore[attr-defined]
                state,
                "plan",
                {
                    "actions": ["approve_execute", "revise"],
                    "labels": {
                        "approve_execute": "批准并开始执行",
                        "revise": "继续修改计划",
                    },
                },
            )

    # --- terminal ---
    def terminal_open(self, tid: str, *, cols: int = 120, rows: int = 32, shell: str | None = None) -> dict[str, Any]:
        state = self._get(tid)  # type: ignore[attr-defined]
        if state is None:
            raise KeyError(tid)
        cwd = self._workdir_for(state)
        preferred = shell or getattr(self, "default_terminal", "") or ""
        session = terminal_manager.get_or_create(tid, cwd, shell=preferred or None, cols=cols, rows=rows)
        hist = bytes(session.history)
        return {
            "ok": True,
            "session": tid,
            "cwd": str(session.cwd),
            "shell": session.shell_id,
            "cols": session.cols,
            "rows": session.rows,
            "history_b64": base64.b64encode(hist).decode("ascii"),
        }

    def terminal_input(self, tid: str, data: str = "", *, data_b64: str = "") -> dict[str, Any]:
        state = self._get(tid)  # type: ignore[attr-defined]
        if state is None:
            raise KeyError(tid)
        session = terminal_manager.get(tid)
        if session is None or not session.alive:
            self.terminal_open(tid)
            session = terminal_manager.get(tid)
        assert session is not None
        if data_b64:
            raw = base64.b64decode(data_b64)
            session.write(raw)
        else:
            session.write(data)
        return {"ok": True}

    def terminal_resize(self, tid: str, cols: int, rows: int) -> dict[str, Any]:
        session = terminal_manager.get(tid)
        if session is None:
            self.terminal_open(tid, cols=cols, rows=rows)
            session = terminal_manager.get(tid)
        assert session is not None
        session.resize(cols, rows)
        return {"ok": True, "cols": session.cols, "rows": session.rows}

    def terminal_read(self, tid: str, lines: int = 80) -> dict[str, Any]:
        session = terminal_manager.get(tid)
        if session is None:
            return {"ok": True, "output": "", "alive": False}
        return {
            "ok": True,
            "alive": session.alive,
            "cwd": str(session.cwd),
            "output": session.read_plain_lines(lines),
        }

    def subscribe_terminal(self, tid: str) -> queue.Queue:
        """返回字节块队列；调用方需在结束时 unsubscribe。"""
        q: queue.Queue = queue.Queue(maxsize=256)
        session = terminal_manager.get(tid)
        if session is None:
            self.terminal_open(tid)
            session = terminal_manager.get(tid)
        assert session is not None

        def _cb(data: bytes) -> None:
            try:
                q.put_nowait(data)
            except queue.Full:
                try:
                    q.get_nowait()
                except queue.Empty:
                    pass
                try:
                    q.put_nowait(data)
                except queue.Full:
                    pass

        session.subscribe(_cb)
        # 哨兵：把 unsubscribe 挂在 queue 上
        q._lingshu_unsub = lambda: session.unsubscribe(_cb)  # type: ignore[attr-defined]
        return q

    def list_terminal_shells(self) -> dict[str, Any]:
        return {
            "shells": detect_shells(),
            "default": getattr(self, "default_terminal", "") or "",
        }

    def set_default_terminal(self, shell_id: str) -> dict[str, Any]:
        self.default_terminal = (shell_id or "").strip()  # type: ignore[attr-defined]
        terminal_manager.default_shell = self.default_terminal  # type: ignore[attr-defined]
        self._persist_ui_prefs_phase2a()
        return self.list_terminal_shells()

    def _persist_ui_prefs_phase2a(self) -> None:
        # 扩展 ui_prefs
        try:
            path = self.ui_prefs_path  # type: ignore[attr-defined]
            data: dict[str, Any] = {}
            if path.is_file():
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    data = {}
            if not isinstance(data, dict):
                data = {}
            data["theme"] = getattr(self, "ui_theme", "light")
            data["workdir"] = getattr(self, "_ui_workdir", "") or str(self.settings.workdir)  # type: ignore[attr-defined]
            data["default_terminal"] = getattr(self, "default_terminal", "") or ""
            from lingshu.hub import _atomic_write_json

            _atomic_write_json(path, data)
        except OSError:
            pass

    # --- worktree ops ---
    def git_repo_info(self) -> dict[str, Any]:
        root = Path(self.settings.workdir).expanduser().resolve()  # type: ignore[attr-defined]
        ok_repo = worktree.is_git_repo(root)
        return {
            "is_git": ok_repo,
            "repo_root": str(worktree.git_toplevel(root) or root) if ok_repo else "",
            "branch": worktree.current_branch(root) if ok_repo else "",
            "workdir": str(root),
        }

    def worktree_changes(self, tid: str) -> dict[str, Any]:
        state = self._get(tid)  # type: ignore[attr-defined]
        if state is None:
            raise KeyError(tid)
        if not state.worktree_path:
            raise ValueError("当前会话不是 Worktree 会话")
        return worktree.list_worktree_changes(Path(state.worktree_path))

    def worktree_handoff(self, tid: str, *, strategy: str = "merge") -> dict[str, Any]:
        state = self._get(tid)  # type: ignore[attr-defined]
        if state is None:
            raise KeyError(tid)
        if not state.worktree_path:
            raise ValueError("当前会话不是 Worktree 会话")
        root = Path(state.repo_root or self.settings.workdir)  # type: ignore[attr-defined]
        return worktree.handoff_to_local(root, Path(state.worktree_path), strategy=strategy)

    def delete_thread(self, tid: str, *, cleanup_worktree: bool | None = None) -> dict[str, Any]:
        state = self._get(tid)  # type: ignore[attr-defined]
        if state is None:
            raise KeyError(tid)
        result: dict[str, Any] = {"ok": True, "id": tid}
        # 必须先关闭 PTY，释放 Windows 文件句柄，再清理 Worktree 目录
        terminal_manager.close(tid)
        if state.worktree_path and cleanup_worktree:
            try:
                root = Path(state.repo_root or self.settings.workdir)  # type: ignore[attr-defined]
                result["worktree"] = worktree.remove_worktree(root, Path(state.worktree_path))
            except Exception as exc:
                result["ok"] = False
                result["worktree_error"] = str(exc)
                # 仍移除会话元数据，但如实报告清理失败（绝不静默假成功）
        with self._lock:  # type: ignore[attr-defined]
            self.threads.pop(tid, None)  # type: ignore[attr-defined]
        self._persist_threads()  # type: ignore[attr-defined]
        return result

    # --- skills / mcp / plugins ---
    def list_skills(self) -> dict[str, Any]:
        items = [s.as_dict() for s in skills.discover_skills(Path(self.settings.workdir))]  # type: ignore[attr-defined]
        return {"skills": items}

    def set_skill_enabled(self, name: str, enabled: bool) -> dict[str, Any]:
        return skills.set_skill_enabled(name, enabled)

    def import_skill(self, path: str, *, user_level: bool = True) -> dict[str, Any]:
        return skills.import_skill_dir(Path(path), user_level=user_level, workdir=Path(self.settings.workdir))  # type: ignore[attr-defined]

    def create_skill(self, name: str, description: str = "", body: str = "") -> dict[str, Any]:
        return skills.create_skill(name, description, body=body, workdir=Path(self.settings.workdir))  # type: ignore[attr-defined]

    def read_skill(self, name: str) -> dict[str, Any]:
        return skills.read_skill(name, Path(self.settings.workdir))  # type: ignore[attr-defined]

    def list_mcp_servers(self) -> dict[str, Any]:
        mcp_client.mcp_manager.reload(Path(self.settings.workdir))  # type: ignore[attr-defined]
        return {"servers": mcp_client.mcp_manager.list_servers()}

    def upsert_mcp_server(self, name: str, config: dict[str, Any], *, scope: str = "user") -> dict[str, Any]:
        return mcp_client.mcp_manager.upsert_server(
            name, config, scope=scope, workdir=Path(self.settings.workdir)  # type: ignore[attr-defined]
        )

    def delete_mcp_server(self, name: str, *, scope: str = "user") -> dict[str, Any]:
        return mcp_client.mcp_manager.delete_server(
            name, scope=scope, workdir=Path(self.settings.workdir)  # type: ignore[attr-defined]
        )

    def set_mcp_enabled(self, name: str, enabled: bool) -> dict[str, Any]:
        return mcp_client.mcp_manager.set_enabled(name, enabled, workdir=Path(self.settings.workdir))  # type: ignore[attr-defined]

    def test_mcp_server(self, name: str) -> dict[str, Any]:
        return mcp_client.mcp_manager.test_connection(name)

    def list_plugins(self) -> dict[str, Any]:
        return {"plugins": plugins.list_installed_plugins()}

    def import_plugin(self, path: str) -> dict[str, Any]:
        return plugins.import_plugin(Path(path))

    def set_plugin_enabled(self, plugin_id: str, enabled: bool) -> dict[str, Any]:
        return plugins.set_plugin_enabled(plugin_id, enabled)

    def uninstall_plugin(self, plugin_id: str) -> dict[str, Any]:
        return plugins.uninstall_plugin(plugin_id)

    def register_mcp_tools_on_agent(self, state: "ThreadState") -> None:
        agent = state.agent
        if agent is None:
            return
        tools = mcp_client.mcp_manager.ensure_connected_tools(self._workdir_for(state))
        for t in tools:
            name = t.qualified_name
            if name in agent.registry.names():
                continue

            def _handler(ctx, args, tool=t):
                if getattr(ctx, "plan_mode", False):
                    return err("计划模式下禁止调用 MCP 工具")
                # 三档权限：full 跳过；ask / approve_for_me 对未知 MCP 均需批准
                if not ctx.auto_approve:
                    reason = f"MCP 工具调用需要批准：{tool.server}/{tool.name}"
                    if ctx.confirm is None or not ctx.confirm(reason):
                        return err("用户拒绝 MCP 工具调用", tool=tool.name)
                try:
                    return mcp_client.mcp_manager.call_tool(
                        tool.qualified_name, args or {}, server=tool.server
                    )
                except Exception as exc:
                    return err(redact_text(str(exc)), tool=tool.name)

            agent.registry.register(
                ToolSpec(
                    name=name,
                    description=f"[MCP:{t.server}] {t.description or t.name}",
                    parameters=t.input_schema
                    or {"type": "object", "properties": {}, "additionalProperties": True},
                    handler=_handler,
                )
            )

    def prepare_agent_phase2a(self, state: "ThreadState") -> None:
        agent = state.agent
        if agent is None:
            return
        wd = self._workdir_for(state)
        agent.ctx.workdir = wd
        agent.ctx.terminal_key = state.id
        agent.ctx.plan_mode = bool(state.plan_mode)
        agent.plan_mode = bool(state.plan_mode)
        # 刷新 system workdir
        if agent.messages and agent.messages[0].get("role") == "system":
            base = SYSTEM_PROMPT.format(workdir=str(wd))
            agent.messages[0]["content"] = base
        if state.plan_mode:
            agent.set_plan_mode(True)
        # skills 上下文
        block = skills.skills_context_block(wd)
        if block and agent.messages and agent.messages[0].get("role") == "system":
            content = str(agent.messages[0].get("content") or "")
            if "【可用 Skills】" not in content:
                agent.messages[0]["content"] = content.rstrip() + "\n\n" + block
        self.register_mcp_tools_on_agent(state)
