"""定时任务 Automations：Standalone / Thread Automation + Triage 收件箱。

持久化至 ~/.lingshu/automations.json；重启后由调度器恢复。
静默完成（无新发现）自动归档，不污染待处理收件箱。
"""

from __future__ import annotations

import json
import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from lingshu.redact import redact_text

DEFAULT_PATH = Path.home() / ".lingshu" / "automations.json"

_EVERY_RE = re.compile(r"^@every\s+(\d+)\s*([smhd])$", re.I)
_CRON_RE = re.compile(r"^(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)$")


def _atomic_write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        tmp.chmod(0o600)
    except OSError:
        pass
    tmp.replace(path)


def parse_every(expr: str) -> int | None:
    """解析 ``@every 30m`` → 秒；非法返回 None。"""
    m = _EVERY_RE.match((expr or "").strip())
    if not m:
        return None
    n = int(m.group(1))
    unit = m.group(2).lower()
    mult = {"s": 1, "m": 60, "h": 3600, "d": 86400}[unit]
    sec = n * mult
    return sec if sec >= 1 else None


def _match_field(field: str, value: int, *, min_v: int, max_v: int) -> bool:
    field = field.strip()
    if field == "*":
        return True
    for part in field.split(","):
        part = part.strip()
        if not part:
            continue
        if part.startswith("*/"):
            try:
                step = int(part[2:])
            except ValueError:
                return False
            if step <= 0:
                return False
            if (value - min_v) % step == 0:
                return True
            continue
        if "-" in part:
            a, _, b = part.partition("-")
            try:
                lo, hi = int(a), int(b)
            except ValueError:
                return False
            if lo <= value <= hi:
                return True
            continue
        try:
            if int(part) == value:
                return True
        except ValueError:
            return False
    return False


def cron_matches(expr: str, ts: float | None = None) -> bool:
    """简易 5 段 cron（分 时 日 月 周）匹配本地时间。"""
    m = _CRON_RE.match((expr or "").strip())
    if not m:
        return False
    minute, hour, dom, month, dow = m.groups()
    t = time.localtime(ts if ts is not None else time.time())
    # cron DOW: 0=Sun .. 6=Sat；Python tm_wday: 0=Mon .. 6=Sun → 转换
    py_dow = (t.tm_wday + 1) % 7
    return (
        _match_field(minute, t.tm_min, min_v=0, max_v=59)
        and _match_field(hour, t.tm_hour, min_v=0, max_v=23)
        and _match_field(dom, t.tm_mday, min_v=1, max_v=31)
        and _match_field(month, t.tm_mon, min_v=1, max_v=12)
        and _match_field(dow, py_dow, min_v=0, max_v=6)
    )


def looks_silent_result(text: str, *, failed: bool = False) -> bool:
    """无新发现 / 静默完成 → 应自动归档。"""
    if failed:
        return False
    body = (text or "").strip().lower()
    if not body:
        return True
    silent_markers = (
        "无新发现",
        "没有新发现",
        "静默完成",
        "无变更",
        "没有变更",
        "nothing new",
        "no new findings",
        "no changes",
        "silent",
    )
    if any(m in body for m in silent_markers):
        return True
    # 极短且无告警词 → 视为静默
    alert_markers = ("错误", "失败", "告警", "发现", "需要", "error", "fail", "warning", "found")
    if len(body) < 40 and not any(m in body for m in alert_markers):
        return True
    return False


@dataclass
class AutomationTask:
    id: str
    name: str
    kind: str  # standalone | thread
    schedule: str  # 5-field cron or @every Nm
    prompt: str = ""
    enabled: bool = True
    project_path: str = ""
    model: str = ""
    env: str = "local"  # local | worktree
    thread_id: str = ""
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    last_run_at: float = 0.0
    next_run_at: float = 0.0
    run_count: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "kind": self.kind,
            "schedule": self.schedule,
            "prompt": self.prompt,
            "enabled": self.enabled,
            "project_path": self.project_path,
            "model": self.model,
            "env": self.env,
            "thread_id": self.thread_id,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "last_run_at": self.last_run_at,
            "next_run_at": self.next_run_at,
            "run_count": self.run_count,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AutomationTask":
        return cls(
            id=str(data.get("id") or uuid.uuid4().hex[:12]),
            name=str(data.get("name") or "未命名任务").strip() or "未命名任务",
            kind="thread" if str(data.get("kind") or "") == "thread" else "standalone",
            schedule=str(data.get("schedule") or "").strip(),
            prompt=str(data.get("prompt") or ""),
            enabled=bool(data.get("enabled", True)),
            project_path=str(data.get("project_path") or ""),
            model=str(data.get("model") or ""),
            env="worktree" if str(data.get("env") or "") == "worktree" else "local",
            thread_id=str(data.get("thread_id") or ""),
            created_at=float(data.get("created_at") or time.time()),
            updated_at=float(data.get("updated_at") or time.time()),
            last_run_at=float(data.get("last_run_at") or 0),
            next_run_at=float(data.get("next_run_at") or 0),
            run_count=int(data.get("run_count") or 0),
        )


@dataclass
class TriageItem:
    id: str
    automation_id: str
    automation_name: str
    thread_id: str
    summary: str
    status: str  # unread | read | archived
    silent: bool = False
    failed: bool = False
    created_at: float = field(default_factory=time.time)
    run_id: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "automation_id": self.automation_id,
            "automation_name": self.automation_name,
            "thread_id": self.thread_id,
            "summary": self.summary,
            "status": self.status,
            "silent": self.silent,
            "failed": self.failed,
            "created_at": self.created_at,
            "run_id": self.run_id,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TriageItem":
        return cls(
            id=str(data.get("id") or uuid.uuid4().hex[:10]),
            automation_id=str(data.get("automation_id") or ""),
            automation_name=str(data.get("automation_name") or ""),
            thread_id=str(data.get("thread_id") or ""),
            summary=str(data.get("summary") or ""),
            status=str(data.get("status") or "unread"),
            silent=bool(data.get("silent")),
            failed=bool(data.get("failed")),
            created_at=float(data.get("created_at") or time.time()),
            run_id=str(data.get("run_id") or ""),
        )


@dataclass
class RunRecord:
    id: str
    automation_id: str
    thread_id: str
    started_at: float
    finished_at: float = 0.0
    ok: bool = True
    silent: bool = False
    summary: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "automation_id": self.automation_id,
            "thread_id": self.thread_id,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "ok": self.ok,
            "silent": self.silent,
            "summary": self.summary,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RunRecord":
        return cls(
            id=str(data.get("id") or uuid.uuid4().hex[:10]),
            automation_id=str(data.get("automation_id") or ""),
            thread_id=str(data.get("thread_id") or ""),
            started_at=float(data.get("started_at") or 0),
            finished_at=float(data.get("finished_at") or 0),
            ok=bool(data.get("ok", True)),
            silent=bool(data.get("silent")),
            summary=str(data.get("summary") or ""),
        )


def compute_next_run(schedule: str, *, after: float | None = None) -> float:
    now = after if after is not None else time.time()
    every = parse_every(schedule)
    if every is not None:
        return now + every
    if _CRON_RE.match((schedule or "").strip()):
        # 扫描未来 24h 内下一分钟命中
        t = int(now) // 60 * 60 + 60
        for _ in range(60 * 24 + 2):
            if cron_matches(schedule, float(t)):
                return float(t)
            t += 60
    return now + 3600


class AutomationStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path else DEFAULT_PATH
        self.tasks: dict[str, AutomationTask] = {}
        self.triage: list[TriageItem] = []
        self.runs: list[RunRecord] = []
        self._lock = threading.RLock()
        self.load()

    def load(self) -> None:
        with self._lock:
            self.tasks = {}
            self.triage = []
            self.runs = []
            if not self.path.is_file():
                return
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                return
            if not isinstance(data, dict):
                return
            for item in data.get("tasks") or []:
                if isinstance(item, dict):
                    task = AutomationTask.from_dict(item)
                    self.tasks[task.id] = task
            for item in data.get("triage") or []:
                if isinstance(item, dict):
                    self.triage.append(TriageItem.from_dict(item))
            for item in data.get("runs") or []:
                if isinstance(item, dict):
                    self.runs.append(RunRecord.from_dict(item))

    def save(self) -> None:
        with self._lock:
            payload = {
                "tasks": [t.as_dict() for t in self.tasks.values()],
                "triage": [t.as_dict() for t in self.triage[-500:]],
                "runs": [r.as_dict() for r in self.runs[-500:]],
            }
            _atomic_write(self.path, payload)

    def list_tasks(self) -> list[dict[str, Any]]:
        with self._lock:
            return [t.as_dict() for t in sorted(self.tasks.values(), key=lambda x: -x.updated_at)]

    def get(self, task_id: str) -> AutomationTask | None:
        with self._lock:
            return self.tasks.get(task_id)

    def upsert(self, data: dict[str, Any]) -> AutomationTask:
        with self._lock:
            tid = str(data.get("id") or "").strip()
            if tid and tid in self.tasks:
                task = self.tasks[tid]
                for key in (
                    "name",
                    "kind",
                    "schedule",
                    "prompt",
                    "project_path",
                    "model",
                    "env",
                    "thread_id",
                ):
                    if key in data and data[key] is not None:
                        setattr(task, key, data[key] if key != "kind" else (
                            "thread" if data[key] == "thread" else "standalone"
                        ))
                if "enabled" in data and data["enabled"] is not None:
                    task.enabled = bool(data["enabled"])
                task.kind = "thread" if task.kind == "thread" else "standalone"
                task.env = "worktree" if task.env == "worktree" else "local"
                task.updated_at = time.time()
            else:
                task = AutomationTask.from_dict(data)
                if not task.schedule:
                    raise ValueError("schedule 不能为空（5 段 Cron 或 @every 30m）")
                if parse_every(task.schedule) is None and not _CRON_RE.match(task.schedule.strip()):
                    raise ValueError("schedule 格式无效，请使用 5 段 Cron 或 @every 30m")
                if task.kind == "thread" and not task.thread_id:
                    raise ValueError("会话定时任务必须绑定 thread_id")
                task.next_run_at = compute_next_run(task.schedule)
                self.tasks[task.id] = task
            if parse_every(task.schedule) is None and not _CRON_RE.match(task.schedule.strip()):
                raise ValueError("schedule 格式无效，请使用 5 段 Cron 或 @every 30m")
            if not task.next_run_at:
                task.next_run_at = compute_next_run(task.schedule)
            self.save()
            return task

    def delete(self, task_id: str) -> bool:
        with self._lock:
            removed = self.tasks.pop(task_id, None) is not None
            if removed:
                self.save()
            return removed

    def set_enabled(self, task_id: str, enabled: bool) -> AutomationTask:
        with self._lock:
            task = self.tasks.get(task_id)
            if task is None:
                raise KeyError(task_id)
            task.enabled = bool(enabled)
            task.updated_at = time.time()
            if enabled and (not task.next_run_at or task.next_run_at < time.time()):
                task.next_run_at = compute_next_run(task.schedule)
            self.save()
            return task

    def list_triage(self, *, unread_only: bool = False) -> list[dict[str, Any]]:
        with self._lock:
            items = [t for t in self.triage if t.status != "archived"]
            if unread_only:
                items = [t for t in items if t.status == "unread"]
            return [t.as_dict() for t in sorted(items, key=lambda x: -x.created_at)]

    def mark_triage(self, item_id: str, *, status: str) -> TriageItem:
        if status not in {"unread", "read", "archived"}:
            raise ValueError("status 必须是 unread / read / archived")
        with self._lock:
            for item in self.triage:
                if item.id == item_id:
                    item.status = status
                    self.save()
                    return item
            raise KeyError(item_id)

    def list_runs(self, automation_id: str) -> list[dict[str, Any]]:
        with self._lock:
            items = [r for r in self.runs if r.automation_id == automation_id]
            return [r.as_dict() for r in sorted(items, key=lambda x: -x.started_at)]

    def record_run_result(
        self,
        task: AutomationTask,
        *,
        thread_id: str,
        summary: str,
        failed: bool = False,
    ) -> tuple[RunRecord, TriageItem | None]:
        silent = looks_silent_result(summary, failed=failed)
        run = RunRecord(
            id=uuid.uuid4().hex[:10],
            automation_id=task.id,
            thread_id=thread_id,
            started_at=time.time(),
            finished_at=time.time(),
            ok=not failed,
            silent=silent and not failed,
            summary=redact_text(summary or "")[:500],
        )
        triage: TriageItem | None = None
        with self._lock:
            task.last_run_at = time.time()
            task.run_count += 1
            task.next_run_at = compute_next_run(task.schedule, after=task.last_run_at)
            task.updated_at = time.time()
            self.runs.append(run)
            if silent and not failed:
                # 静默完成：写入归档 triage（不进待处理）
                triage = TriageItem(
                    id=uuid.uuid4().hex[:10],
                    automation_id=task.id,
                    automation_name=task.name,
                    thread_id=thread_id,
                    summary=run.summary or "静默完成",
                    status="archived",
                    silent=True,
                    failed=False,
                    run_id=run.id,
                )
            else:
                triage = TriageItem(
                    id=uuid.uuid4().hex[:10],
                    automation_id=task.id,
                    automation_name=task.name,
                    thread_id=thread_id,
                    summary=run.summary or ("运行失败" if failed else "有新发现"),
                    status="unread",
                    silent=False,
                    failed=failed,
                    run_id=run.id,
                )
            self.triage.append(triage)
            self.save()
        return run, triage

    def due_tasks(self, now: float | None = None) -> list[AutomationTask]:
        ts = now if now is not None else time.time()
        with self._lock:
            out: list[AutomationTask] = []
            for task in self.tasks.values():
                if not task.enabled:
                    continue
                if task.next_run_at and task.next_run_at <= ts:
                    out.append(task)
                    continue
                # cron：同一分钟内只触发一次（靠 last_run_at 防抖）
                every = parse_every(task.schedule)
                if every is None and cron_matches(task.schedule, ts):
                    if task.last_run_at and ts - task.last_run_at < 50:
                        continue
                    out.append(task)
            return out


class AutomationScheduler:
    """后台调度器：tick 检查到期任务并回调执行。"""

    def __init__(
        self,
        store: AutomationStore,
        on_run: Callable[[AutomationTask], None],
        *,
        interval_sec: float = 15.0,
    ) -> None:
        self.store = store
        self.on_run = on_run
        self.interval_sec = max(1.0, float(interval_sec))
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._running: set[str] = set()
        self._lock = threading.Lock()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="lingshu-automations", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.wait(self.interval_sec):
            try:
                self.tick()
            except Exception:
                continue

    def tick(self) -> None:
        for task in self.store.due_tasks():
            with self._lock:
                if task.id in self._running:
                    continue
                self._running.add(task.id)
            try:
                self.on_run(task)
            finally:
                with self._lock:
                    self._running.discard(task.id)
