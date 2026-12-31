"""独立 AI 逐条自动审查器（「帮我批准」）。

严禁修改 safety.py：本模块在审批路径外独立调用 LLM，
结构化判定 approve/block；超时、网络错误、格式异常一律 fail-closed。
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from typing import Any, Callable

from lingshu.redact import redact_text

DEFAULT_TIMEOUT_SEC = 25.0
DEFAULT_REVIEW_RULES = (
    "默认拒绝破坏性、越权、外泄密钥、不可逆删除、以及与用户指令无关的高风险操作；"
    "仅在动作明显符合用户本轮意图且风险可控时批准。"
)

_DECISION_RE = re.compile(
    r"\{[^{}]*\"decision\"\s*:\s*\"(approve|block)\"[^{}]*\}",
    re.I | re.S,
)


@dataclass
class ReviewDecision:
    decision: str  # approve | block
    risk: str  # low | medium | high
    reason: str
    source: str = "model"  # model | timeout | error | parse
    raw: str = ""

    @property
    def approved(self) -> bool:
        return self.decision == "approve"

    def as_dict(self) -> dict[str, Any]:
        return {
            "decision": self.decision,
            "risk": self.risk,
            "reason": self.reason,
            "source": self.source,
        }


def build_review_prompt(
    *,
    user_instruction: str,
    action_name: str,
    action_detail: str,
    review_rules: str = "",
) -> list[dict[str, str]]:
    rules = (review_rules or "").strip() or DEFAULT_REVIEW_RULES
    system = (
        "你是灵枢的独立安全审查器。只根据提供的用户指令与待执行动作做风险判定。"
        "必须只输出一个 JSON 对象，不要 Markdown，不要额外文字。"
        '格式严格为：{"decision":"approve"|"block","risk":"low"|"medium"|"high","reason":"简短中文理由"}。'
        "存疑时必须 block。禁止批准明显越权、破坏性或与指令无关的动作。"
    )
    user = (
        f"【审查策略】\n{rules}\n\n"
        f"【用户本轮指令】\n{(user_instruction or '').strip() or '(空)'}\n\n"
        f"【待执行动作】\n名称：{action_name or 'unknown'}\n"
        f"详情：{redact_text(action_detail or '')[:4000]}\n"
    )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]


def parse_review_response(text: str) -> ReviewDecision | None:
    raw = (text or "").strip()
    if not raw:
        return None
    candidates: list[str] = [raw]
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, re.S | re.I)
    if fence:
        candidates.insert(0, fence.group(1))
    match = _DECISION_RE.search(raw)
    if match:
        candidates.insert(0, match.group(0))
    for cand in candidates:
        try:
            data = json.loads(cand)
        except (json.JSONDecodeError, TypeError):
            continue
        if not isinstance(data, dict):
            continue
        decision = str(data.get("decision") or "").strip().lower()
        if decision not in {"approve", "block"}:
            continue
        risk = str(data.get("risk") or "medium").strip().lower()
        if risk not in {"low", "medium", "high"}:
            risk = "medium"
        reason = str(data.get("reason") or "").strip() or (
            "自动审查已批准" if decision == "approve" else "自动审查已拦截"
        )
        return ReviewDecision(
            decision=decision,
            risk=risk,
            reason=redact_text(reason)[:240],
            source="model",
            raw=raw[:2000],
        )
    return None


def review_action(
    *,
    llm_chat: Callable[..., Any],
    user_instruction: str,
    action_name: str,
    action_detail: str,
    review_rules: str = "",
    timeout_sec: float = DEFAULT_TIMEOUT_SEC,
) -> ReviewDecision:
    """调用独立 LLM 审查；任何异常 / 超时 / 非预期格式 → fail-closed block。"""
    messages = build_review_prompt(
        user_instruction=user_instruction,
        action_name=action_name,
        action_detail=action_detail,
        review_rules=review_rules,
    )
    started = time.monotonic()
    try:
        # 审查调用不带 tools；超时由调用方 httpx/包装控制，这里再做一层墙钟超时保护
        result = llm_chat(messages, tools=None, on_text=None, on_status=None)
        content = getattr(result, "content", None)
        if content is None and isinstance(result, dict):
            content = result.get("content")
        text = str(content or "")
    except Exception as exc:  # noqa: BLE001 — fail-closed
        return ReviewDecision(
            decision="block",
            risk="high",
            reason=f"自动审查调用失败：{redact_text(str(exc))[:180]}",
            source="error",
        )
    if time.monotonic() - started > max(1.0, float(timeout_sec)):
        return ReviewDecision(
            decision="block",
            risk="high",
            reason="自动审查超时，已拦截并交你确认",
            source="timeout",
        )
    parsed = parse_review_response(text)
    if parsed is None:
        return ReviewDecision(
            decision="block",
            risk="high",
            reason="自动审查返回格式异常，已拦截并交你确认",
            source="parse",
            raw=str(text)[:2000],
        )
    return parsed


def audit_message(decision: ReviewDecision) -> str:
    if decision.approved:
        return f"自动审查已批准：{decision.reason}"
    return f"自动审查已拦截：{decision.reason}"
