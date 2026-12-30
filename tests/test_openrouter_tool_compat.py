"""OpenRouter free + tools：路由失败回退、瞬时重试、消息清洗与 diff 评论链路。"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

import httpx
import pytest

from lingshu.agent import Agent
from lingshu.config import Settings
from lingshu.llm import (
    LLMError,
    OpenAICompatClient,
    _sanitize_messages,
    _tool_fallbacks_for,
)
from lingshu.llm import ChatResult, ToolCall


def _settings(tmp_path: Path, *, model: str = "openrouter/free") -> Settings:
    return Settings(
        workdir=tmp_path,
        model=model,
        api_key="sk-test",
        base_url="https://openrouter.ai/api/v1",
    )


def test_sanitize_assistant_null_content() -> None:
    msgs = _sanitize_messages(
        [
            {"role": "system", "content": "s"},
            {"role": "assistant", "content": None, "tool_calls": [{"id": "1"}]},
            {"role": "user", "content": "hi"},
        ]
    )
    assert msgs[1]["content"] == ""
    assert msgs[1]["tool_calls"]


def test_openrouter_tool_payload_adds_fallbacks_and_headers(tmp_path: Path) -> None:
    client = OpenAICompatClient(_settings(tmp_path))
    headers = client._headers()
    assert headers["HTTP-Referer"]
    assert headers["X-Title"] == "Lingshu"

    tools = [{"type": "function", "function": {"name": "write_file", "parameters": {}}}]
    payload = client._build_payload(
        [{"role": "user", "content": "写文件"}],
        tools,
        force_tool_models=False,
        stream=True,
    )
    assert payload["model"] == "openrouter/free"
    assert payload["tool_choice"] == "auto"
    assert payload["provider"] == {"require_parameters": True}
    assert "scaledown/toolcall:free" in payload["models"]
    assert "openrouter/free" not in payload["models"]
    assert len(payload["models"]) <= 3

    forced = client._build_payload(
        [{"role": "user", "content": "写文件"}],
        tools,
        force_tool_models=True,
        stream=True,
    )
    assert forced["model"] == "scaledown/toolcall:free"
    assert "scaledown/toolcall-fast:free" in (forced.get("models") or [])
    assert len(forced.get("models") or []) <= 3


def test_non_openrouter_does_not_add_provider_models(tmp_path: Path) -> None:
    settings = Settings(
        workdir=tmp_path,
        model="deepseek-chat",
        api_key="k",
        base_url="https://api.deepseek.com/v1",
    )
    client = OpenAICompatClient(settings)
    payload = client._build_payload(
        [{"role": "user", "content": "hi"}],
        [{"type": "function", "function": {"name": "write_file", "parameters": {}}}],
        force_tool_models=True,
        stream=True,
    )
    assert "provider" not in payload
    assert "models" not in payload
    assert "HTTP-Referer" not in client._headers()


def test_tool_route_error_retries_with_toolcall_model(tmp_path: Path) -> None:
    client = OpenAICompatClient(_settings(tmp_path))
    calls: list[dict] = []

    class FailThenOkStream:
        def __init__(self, payload):
            self.payload = payload

        def __enter__(self):
            calls.append(dict(self.payload))
            if self.payload.get("model") == "openrouter/free":

                class Bad:
                    status_code = 404

                    def read(self) -> bytes:
                        return (
                            b'{"error":{"message":"No endpoints found that support tool use.'
                            b' Try disabling chat_observe.","code":404}}'
                        )

                    def iter_lines(self):
                        if False:
                            yield ""

                return Bad()

            class Good:
                status_code = 200

                def iter_lines(self):
                    args = json.dumps({"path": "esc-reject-35facc1.txt", "content": "NO"})
                    chunk = {
                        "choices": [
                            {
                                "delta": {
                                    "tool_calls": [
                                        {
                                            "index": 0,
                                            "id": "call_1",
                                            "function": {
                                                "name": "write_file",
                                                "arguments": args,
                                            },
                                        }
                                    ]
                                }
                            }
                        ]
                    }
                    yield f"data: {json.dumps(chunk)}"
                    yield "data: [DONE]"

                def read(self) -> bytes:
                    return b""

            return Good()

        def __exit__(self, *args):
            return False

    client.client = MagicMock()
    client.client.stream.side_effect = lambda method, url, json=None, headers=None: FailThenOkStream(
        json or {}
    )

    tools = [
        {
            "type": "function",
            "function": {
                "name": "write_file",
                "description": "write",
                "parameters": {
                    "type": "object",
                    "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
                    "required": ["path", "content"],
                },
            },
        }
    ]
    result = client.chat(
        [{"role": "user", "content": "请用 write_file 创建文件"}],
        tools=tools,
    )
    assert result.tool_calls
    assert result.tool_calls[0].name == "write_file"
    assert any(c.get("model") == "openrouter/free" for c in calls)
    assert any(c.get("model") == "scaledown/toolcall:free" for c in calls)
    # Never touch resp.text on the failing stream response.
    assert "without having called" not in str(result)


def test_transient_429_retries_same_strategy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    client = OpenAICompatClient(_settings(tmp_path, model="scaledown/toolcall:free"))
    sleeps: list[float] = []
    monkeypatch.setattr("lingshu.llm.time.sleep", lambda s: sleeps.append(s))
    hits = {"n": 0}

    class Flaky:
        def __enter__(self):
            hits["n"] += 1
            if hits["n"] == 1:

                class Bad:
                    status_code = 429

                    def read(self) -> bytes:
                        return b'{"error":{"message":"Rate limit","code":429}}'

                    def iter_lines(self):
                        if False:
                            yield ""

                return Bad()

            class Good:
                status_code = 200

                def iter_lines(self):
                    payload = {"choices": [{"delta": {"content": "ok"}}]}
                    yield f"data: {json.dumps(payload)}"
                    yield "data: [DONE]"

                def read(self) -> bytes:
                    return b""

            return Good()

        def __exit__(self, *args):
            return False

    client.client = MagicMock()
    client.client.stream.return_value = Flaky()
    result = client.chat([{"role": "user", "content": "hi"}], tools=None)
    assert result.content == "ok"
    assert hits["n"] == 2
    assert sleeps


def test_agent_keeps_empty_string_content_for_tool_rounds(tmp_path: Path) -> None:
    class Scripted:
        def __init__(self) -> None:
            self.seen: list[list[dict]] = []

        def chat(self, messages, tools=None, on_text=None, on_status=None):
            self.seen.append([dict(m) for m in messages])
            if messages[-1].get("role") == "user":
                return ChatResult(
                    content="",
                    tool_calls=[
                        ToolCall(
                            id="c1",
                            name="write_file",
                            arguments=json.dumps(
                                {"path": "note.txt", "content": "NO"}, ensure_ascii=False
                            ),
                        )
                    ],
                )
            if on_text:
                on_text("已写好")
            return ChatResult(content="已写好", tool_calls=[])

    llm = Scripted()
    agent = Agent(Settings(workdir=tmp_path, model="m", api_key="k"), llm, auto_approve=True)
    result = agent.ask("请用 write_file 创建 note.txt，内容 NO")
    assert "已写好" in result.text
    assert (tmp_path / "note.txt").read_text(encoding="utf-8") == "NO"
    # Second model call must see assistant tool_calls with content "" (not null).
    second = llm.seen[1]
    assistant = next(m for m in second if m.get("role") == "assistant" and m.get("tool_calls"))
    assert assistant["content"] == ""


def test_diff_comment_prompt_wiring_in_ui() -> None:
    root = Path(__file__).resolve().parents[1]
    js = (root / "src/lingshu/desktop_ui/app.js").read_text(encoding="utf-8")
    assert "发给主会话" in js
    assert "请根据代码审查评论修复：" in js
    assert "await sendMessage(prompt)" in js
    assert "scaledown/toolcall:free" in js


def test_tool_fallbacks_exclude_current_model() -> None:
    assert "scaledown/toolcall:free" not in _tool_fallbacks_for("scaledown/toolcall:free")
    assert "scaledown/toolcall:free" in _tool_fallbacks_for("openrouter/free")
