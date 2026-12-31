"""目标 Goals：会话级自动迭代闭环。

硬上限防止无限循环烧 Token；支持 pause / resume / edit / clear。
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any

DEFAULT_MAX_ROUNDS = 5
HARD_MAX_ROUNDS = 20

STATUS_RUNNING = "running"
STATUS_PAUSED = "paused"
STATUS_ACHIEVED = "achieved"
STATUS_LIMIT = "limit"
STATUS_CLEARED = "cleared"

STATUS_LABELS = {
    STATUS_RUNNING: "进行中",
    STATUS_PAUSED: "已暂停",
    STATUS_ACHIEVED: "已达成",
    STATUS_LIMIT: "已达上限",
    STATUS_CLEARED: "已清除",
}

_ACHIEVED_MARKERS = (
    "目标已达成",
    "验收通过",
    "已完成目标",
    "goal achieved",
    "acceptance passed",
    "all checks passed",
    "验收标准已满足",
)


@dataclass
class GoalState:
    description: str
    acceptance: str = ""
    max_rounds: int = DEFAULT_MAX_ROUNDS
    round: int = 0
    status: str = STATUS_RUNNING
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    last_summary: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "description": self.description,
            "acceptance": self.acceptance,
            "max_rounds": self.max_rounds,
            "round": self.round,
            "status": self.status,
            "status_label": STATUS_LABELS.get(self.status, self.status),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "last_summary": self.last_summary,
            "active": self.status in {STATUS_RUNNING, STATUS_PAUSED},
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "GoalState | None":
        if not isinstance(data, dict):
            return None
        desc = str(data.get("description") or "").strip()
        if not desc:
            return None
        max_rounds = clamp_max_rounds(data.get("max_rounds"))
        status = str(data.get("status") or STATUS_RUNNING)
        if status not in STATUS_LABELS:
            status = STATUS_RUNNING
        return cls(
            description=desc,
            acceptance=str(data.get("acceptance") or ""),
            max_rounds=max_rounds,
            round=max(0, int(data.get("round") or 0)),
            status=status,
            created_at=float(data.get("created_at") or time.time()),
            updated_at=float(data.get("updated_at") or time.time()),
            last_summary=str(data.get("last_summary") or ""),
        )


def clamp_max_rounds(value: Any) -> int:
    try:
        n = int(value)
    except (TypeError, ValueError):
        n = DEFAULT_MAX_ROUNDS
    return max(1, min(n, HARD_MAX_ROUNDS))


def create_goal(
    description: str,
    *,
    acceptance: str = "",
    max_rounds: int = DEFAULT_MAX_ROUNDS,
) -> GoalState:
    desc = (description or "").strip()
    if not desc:
        raise ValueError("目标描述不能为空")
    return GoalState(
        description=desc,
        acceptance=(acceptance or "").strip(),
        max_rounds=clamp_max_rounds(max_rounds),
        round=0,
        status=STATUS_RUNNING,
    )


def pause_goal(goal: GoalState) -> GoalState:
    if goal.status == STATUS_RUNNING:
        goal.status = STATUS_PAUSED
        goal.updated_at = time.time()
    return goal


def resume_goal(goal: GoalState) -> GoalState:
    if goal.status == STATUS_PAUSED:
        goal.status = STATUS_RUNNING
        goal.updated_at = time.time()
    return goal


def edit_goal(
    goal: GoalState,
    *,
    description: str | None = None,
    acceptance: str | None = None,
    max_rounds: int | None = None,
) -> GoalState:
    if description is not None:
        desc = description.strip()
        if not desc:
            raise ValueError("目标描述不能为空")
        goal.description = desc
    if acceptance is not None:
        goal.acceptance = acceptance.strip()
    if max_rounds is not None:
        goal.max_rounds = clamp_max_rounds(max_rounds)
        if goal.round >= goal.max_rounds and goal.status == STATUS_RUNNING:
            goal.status = STATUS_LIMIT
    goal.updated_at = time.time()
    return goal


def should_continue(goal: GoalState | None) -> bool:
    if goal is None:
        return False
    return goal.status == STATUS_RUNNING and goal.round < goal.max_rounds


def look_achieved(text: str, *, acceptance: str = "") -> bool:
    body = (text or "").strip().lower()
    if not body:
        return False
    if any(m.lower() in body for m in _ACHIEVED_MARKERS):
        return True
    acc = (acceptance or "").strip().lower()
    if acc and ("通过" in body or "passed" in body) and acc[:40] in body:
        return True
    return False


def advance_after_round(
    goal: GoalState,
    *,
    result_text: str = "",
    failed: bool = False,
) -> GoalState:
    """一轮结束后推进状态。"""
    goal.round = min(goal.round + 1, goal.max_rounds)
    goal.last_summary = (result_text or "")[:500]
    goal.updated_at = time.time()
    if goal.status == STATUS_PAUSED:
        return goal
    if failed:
        # 失败不自动标达成；保持 running 以便用户继续，除非已达上限
        if goal.round >= goal.max_rounds:
            goal.status = STATUS_LIMIT
        return goal
    if look_achieved(result_text, acceptance=goal.acceptance):
        goal.status = STATUS_ACHIEVED
        return goal
    if goal.round >= goal.max_rounds:
        goal.status = STATUS_LIMIT
        return goal
    goal.status = STATUS_RUNNING
    return goal


def next_prompt(goal: GoalState) -> str:
    parts = [
        f"【目标模式 · 第 {goal.round + 1}/{goal.max_rounds} 轮】",
        f"目标：{goal.description}",
    ]
    if goal.acceptance:
        parts.append(f"验收标准/校验命令：{goal.acceptance}")
    parts.append(
        "请推进目标。若已满足验收标准，请在回复中明确写「目标已达成」并简述依据；"
        "否则继续执行必要步骤并说明距达成还差什么。"
    )
    return "\n".join(parts)


_GOAL_CMD = re.compile(
    r"^/goal(?:\s+(pause|resume|edit|clear|\S.*))?$",
    re.I | re.S,
)


def parse_goal_slash(text: str) -> tuple[str, str] | None:
    """解析 `/goal ...` → (action, rest)。action: start|pause|resume|edit|clear。"""
    raw = (text or "").strip()
    if not raw.lower().startswith("/goal"):
        return None
    m = _GOAL_CMD.match(raw)
    if not m:
        return ("start", "")
    rest = (m.group(1) or "").strip()
    low = rest.lower()
    if low in {"pause", "resume", "edit", "clear"}:
        return (low, "")
    if low.startswith("edit "):
        return ("edit", rest[5:].strip())
    if low.startswith("pause") or low.startswith("resume") or low.startswith("clear"):
        return (low.split()[0], "")
    return ("start", rest)
