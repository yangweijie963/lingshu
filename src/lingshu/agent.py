"""Agent 循环：think → tools → 继续，直到模型给出最终回复。"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from lingshu.attachments import content_to_text_only, looks_like_vision_unsupported
from lingshu.config import Settings
from lingshu.llm import ChatResult, LLMClient, LLMError, ToolCall
from lingshu.prompts import SYSTEM_PROMPT
from lingshu.redact import redact_text
from lingshu.session import SessionLog
from lingshu.tools import build_registry
from lingshu.tools.base import CommandRunner, ToolContext, ToolRegistry

OnText = Callable[[str], None]
OnTool = Callable[[str, str], None]
OnEvent = Callable[[str, dict[str, Any]], None]
ShouldCancel = Callable[[], bool]


class AgentInterrupted(Exception):
    """任务被用户中断。"""


@dataclass
class AgentResult:
    text: str
    steps: int
    tool_trace: list[str] = field(default_factory=list)
    interrupted: bool = False


class Agent:
    def __init__(
        self,
        settings: Settings,
        llm: LLMClient,
        *,
        registry: ToolRegistry | None = None,
        confirm: Callable[[str], bool] | None = None,
        auto_approve: bool = False,
        session: SessionLog | None = None,
        on_event: OnEvent | None = None,
        runner: CommandRunner | None = None,
        should_cancel: ShouldCancel | None = None,
    ) -> None:
        self.settings = settings
        self.llm = llm
        self.registry = registry or build_registry()
        self.session = session
        self.on_event = on_event
        self.should_cancel = should_cancel
        self.ctx = ToolContext(
            workdir=settings.workdir,
            confirm_shell=settings.confirm_shell,
            confirm=confirm,
            auto_approve=auto_approve,
            runner=runner,
        )
        self.plan_mode = False
        self.messages: list[dict[str, Any]] = [
            {"role": "system", "content": SYSTEM_PROMPT.format(workdir=str(settings.workdir))}
        ]

    def set_plan_mode(self, enabled: bool) -> None:
        from lingshu.plan_mode import inject_plan_prompt, strip_plan_prompt

        self.plan_mode = bool(enabled)
        self.ctx.plan_mode = bool(enabled)
        if enabled:
            inject_plan_prompt(self.messages)
        else:
            strip_plan_prompt(self.messages)

    def ask(
        self,
        user_text: str,
        *,
        on_text: OnText | None = None,
        on_tool: OnTool | None = None,
        model_content: Any = None,
        display_text: str | None = None,
        event_extra: dict[str, Any] | None = None,
    ) -> AgentResult:
        """向模型提问。

        - ``user_text``：默认用户文本（CLI / 旧调用方不变）。
        - ``model_content``：可选，发给模型的 content（str 或多模态 parts）。
        - ``display_text``：写入事件/会话日志的展示文本（默认 ``user_text``）。
        - ``event_extra``：并入 user 事件 payload（如 attachments / workspace_paths）。
        """
        content = user_text if model_content is None else model_content
        shown = user_text if display_text is None else display_text
        self.messages.append({"role": "user", "content": content})
        if self.session:
            self.session.write("user", shown if isinstance(shown, str) else str(shown))
        payload: dict[str, Any] = {"text": shown}
        if event_extra:
            payload.update(event_extra)
        self._emit("user", payload)

        tools = self.registry.schemas()
        trace: list[str] = []
        final = ""
        vision_fallback_done = False

        for step in range(1, self.settings.max_iterations + 1):
            self._raise_if_cancelled()

            def _stream(piece: str) -> None:
                # 流式输出中也检查中断，避免数字/长文要等整段结束才停
                self._raise_if_cancelled()
                if on_text:
                    on_text(piece)
                self._emit("delta", {"text": piece})

            def _status(message: str) -> None:
                # 复用 notice：桌面端与安卓 ChatEventNormalizer 均已兼容
                self._emit("notice", {"text": message})

            try:
                result: ChatResult = self.llm.chat(
                    self.messages, tools, on_text=_stream, on_status=_status
                )
            except LLMError as exc:
                # 多模态图片被拒：把最后一条 user content 压成纯文本后重试一次
                if (
                    not vision_fallback_done
                    and looks_like_vision_unsupported(exc)
                    and self.messages
                    and self.messages[-1].get("role") == "user"
                    and isinstance(self.messages[-1].get("content"), list)
                ):
                    vision_fallback_done = True
                    self.messages[-1] = {
                        "role": "user",
                        "content": content_to_text_only(
                            self.messages[-1]["content"],
                            vision_unsupported_note=True,
                        ),
                    }
                    self._emit(
                        "notice",
                        {"text": "当前模型不支持图片输入，已自动改为纯文本重试。"},
                    )
                    continue
                raise
            self._raise_if_cancelled()
            if result.tool_calls:
                # 先跑完本轮全部 tool_result，再检查中断，避免留下半截 tool_calls
                assistant_msg: dict[str, Any] = {
                    "role": "assistant",
                    # Prefer "" over null: several OpenRouter/free backends reject content:null
                    # even when tool_calls are present.
                    "content": result.content or "",
                    "tool_calls": [_tool_call_payload(tc) for tc in result.tool_calls],
                }
                self.messages.append(assistant_msg)
                for tc in result.tool_calls:
                    preview = redact_text(tc.arguments)[:200]
                    if on_tool:
                        on_tool(tc.name, preview)
                    self._emit("tool", {"name": tc.name, "preview": preview})
                    if self.should_cancel and self.should_cancel():
                        output = '{"ok": false, "error": "任务已中断"}'
                    else:
                        output = self.registry.execute(self.ctx, tc.name, tc.arguments)
                    self._emit("tool_result", {"name": tc.name, "output": output[:4000]})
                    trace.append(f"{tc.name}: {preview}")
                    if self.session:
                        self.session.write("tool", f"{tc.name} {preview}\n{output[:2000]}")
                    self.messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "name": tc.name,
                            "content": output,
                        }
                    )
                self._raise_if_cancelled()
                continue

            final = result.content or ""
            self.messages.append({"role": "assistant", "content": final})
            if self.session:
                self.session.write("assistant", final)
            self._emit("assistant", {"text": final, "steps": step})
            return AgentResult(text=final, steps=step, tool_trace=trace)

        final = "已达到最大工具调用步数，请把任务拆小后再试，或提高 max_iterations。"
        self._emit("assistant", {"text": final, "steps": self.settings.max_iterations})
        return AgentResult(text=final, steps=self.settings.max_iterations, tool_trace=trace)

    def _raise_if_cancelled(self) -> None:
        if self.should_cancel and self.should_cancel():
            raise AgentInterrupted("任务已中断")

    def _emit(self, kind: str, payload: dict[str, Any]) -> None:
        if self.on_event:
            self.on_event(kind, payload)


def _tool_call_payload(tc: ToolCall) -> dict[str, Any]:
    return {
        "id": tc.id,
        "type": "function",
        "function": {"name": tc.name, "arguments": tc.arguments},
    }
