"""OpenRouter models cap / 404 误判 / 超时切兜底 / 进度回调 / 日志脱敏。"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from unittest.mock import MagicMock

import httpx
import pytest

from lingshu.agent import Agent
from lingshu.config import Settings
from lingshu.llm import (
    LLMError,
    OPENROUTER_MODELS_MAX,
    OpenAICompatClient,
    _cap_openrouter_models,
    _looks_like_timeout_error,
    _looks_like_transient_error,
    _tool_fallbacks_for,
    ensure_lingshu_file_logging,
    httpx_timeout_from_env,
    redact_log_text,
)


def _settings(tmp_path: Path, *, model: str = "openrouter/free") -> Settings:
    return Settings(
        workdir=tmp_path,
        model=model,
        api_key="sk-test-secret-key-123456",
        base_url="https://openrouter.ai/api/v1",
    )


def _tools() -> list[dict]:
    return [
        {
            "type": "function",
            "function": {
                "name": "write_file",
                "description": "write",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                        "content": {"type": "string"},
                    },
                    "required": ["path", "content"],
                },
            },
        }
    ]


def test_openrouter_models_array_strictly_at_most_3(tmp_path: Path) -> None:
    assert OPENROUTER_MODELS_MAX == 3
    assert len(_cap_openrouter_models(_tool_fallbacks_for("openrouter/free"))) <= 3
    assert len(_cap_openrouter_models(["a", "b", "c", "d", "e"])) == 3

    client = OpenAICompatClient(_settings(tmp_path))
    primary = client._build_payload(
        [{"role": "user", "content": "hi"}],
        _tools(),
        force_tool_models=False,
        stream=True,
    )
    assert "models" in primary
    assert len(primary["models"]) <= 3

    forced = client._build_payload(
        [{"role": "user", "content": "hi"}],
        _tools(),
        force_tool_models=True,
        stream=True,
    )
    assert len(forced.get("models") or []) <= 3


def test_http_404_temporarily_is_not_inplace_retry() -> None:
    body = (
        "HTTP 404: Provider returned error: "
        "This model is temporarily rate-limited upstream."
    )
    assert _looks_like_transient_error(404, body) is False
    assert _looks_like_transient_error(400, body) is False
    assert _looks_like_transient_error(401, body) is False
    assert _looks_like_transient_error(403, body) is False
    assert _looks_like_transient_error(422, body) is False
    # 真正可重试
    assert _looks_like_transient_error(429, "rate limit") is True
    assert _looks_like_transient_error(503, "overloaded") is True


def test_http_404_temporarily_switches_fallback_without_sleep(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = OpenAICompatClient(_settings(tmp_path))
    sleeps: list[float] = []
    monkeypatch.setattr("lingshu.llm.time.sleep", lambda s: sleeps.append(s))
    statuses: list[str] = []
    calls: list[dict] = []

    class SeqStream:
        def __init__(self, payload):
            self.payload = payload

        def __enter__(self):
            calls.append(dict(self.payload))
            model = self.payload.get("model")
            if model == "openrouter/free":

                class Bad400:
                    status_code = 400

                    def read(self) -> bytes:
                        return (
                            b'{"error":{"message":"\'models\' array must have 3 items or fewer.",'
                            b'"code":400}}'
                        )

                    def iter_lines(self):
                        if False:
                            yield ""

                return Bad400()

            if model == "scaledown/toolcall:free" and self.payload.get("stream") is True:

                class Bad404:
                    status_code = 404

                    def read(self) -> bytes:
                        return (
                            b'{"error":{"message":"This model is temporarily rate-limited '
                            b'upstream. Please try again.","code":404}}'
                        )

                    def iter_lines(self):
                        if False:
                            yield ""

                return Bad404()

            class Good:
                status_code = 200

                def iter_lines(self):
                    payload = {"choices": [{"delta": {"content": "你好，我是灵枢"}}]}
                    yield f"data: {json.dumps(payload, ensure_ascii=False)}"
                    yield "data: [DONE]"

                def read(self) -> bytes:
                    return b""

            return Good()

        def __exit__(self, *args):
            return False

    client.client = MagicMock()
    client.client.stream.side_effect = lambda *a, **k: SeqStream(k.get("json") or {})
    # 非流式策略也会走 post（第三套兜底）；这里让 stream 第三次成功即可
    # 上面 Good 在非 stream 的 force_tool 也会被 stream 调用——第三策略 stream=False 用 post
    client.client.post.side_effect = lambda *a, **k: MagicMock(
        status_code=200,
        text='{"choices":[{"message":{"content":"你好，我是灵枢"}}]}',
        json=lambda: {"choices": [{"message": {"content": "你好，我是灵枢"}}]},
    )

    result = client.chat(
        [{"role": "user", "content": "你是谁"}],
        tools=_tools(),
        on_status=statuses.append,
    )
    assert "灵枢" in result.content or result.content
    # 404 temporarily 不得触发 time.sleep 原地重试
    assert sleeps == []
    assert any("切换备用模型" in s for s in statuses)
    # 至少尝试了主模型 + 一套兜底
    assert len(calls) >= 2
    assert any(c.get("model") == "openrouter/free" for c in calls)
    assert any(c.get("model") == "scaledown/toolcall:free" for c in calls)


def test_read_timeout_switches_to_next_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = OpenAICompatClient(_settings(tmp_path))
    sleeps: list[float] = []
    monkeypatch.setattr("lingshu.llm.time.sleep", lambda s: sleeps.append(s))
    statuses: list[str] = []
    n = {"i": 0}

    class TimeoutThenOk:
        def __enter__(self):
            n["i"] += 1
            if n["i"] == 1:
                raise httpx.ReadTimeout("The read operation timed out")

            class Good:
                status_code = 200

                def iter_lines(self):
                    payload = {"choices": [{"delta": {"content": "ok-after-fallback"}}]}
                    yield f"data: {json.dumps(payload)}"
                    yield "data: [DONE]"

                def read(self) -> bytes:
                    return b""

            return Good()

        def __exit__(self, *args):
            return False

    client.client = MagicMock()
    client.client.stream.side_effect = lambda *a, **k: TimeoutThenOk()
    result = client.chat(
        [{"role": "user", "content": "hi"}],
        tools=_tools(),
        on_status=statuses.append,
    )
    assert result.content == "ok-after-fallback"
    assert sleeps == []
    assert any("响应较慢" in s or "备用" in s for s in statuses)
    assert _looks_like_timeout_error("请求失败: The read operation timed out")


def test_timeout_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LINGSHU_LLM_CONNECT_TIMEOUT", "12")
    monkeypatch.setenv("LINGSHU_LLM_READ_TIMEOUT", "33")
    t = httpx_timeout_from_env()
    assert t.connect == 12.0
    assert t.read == 33.0


def test_progress_status_emitted_as_notice_via_agent(tmp_path: Path) -> None:
    events: list[tuple[str, dict]] = []

    class FlakyThenOk:
        def __init__(self) -> None:
            self.n = 0

        def chat(self, messages, tools=None, on_text=None, on_status=None):
            self.n += 1
            if self.n == 1 and on_status:
                on_status("当前模型不可用，正在切换备用模型…")
            if on_text:
                on_text("最终回复")
            return __import__("lingshu.llm", fromlist=["ChatResult"]).ChatResult(
                content="最终回复", tool_calls=[]
            )

    agent = Agent(
        Settings(workdir=tmp_path, model="m", api_key="k"),
        FlakyThenOk(),
        auto_approve=True,
        on_event=lambda kind, payload: events.append((kind, payload)),
    )
    result = agent.ask("你是谁")
    assert result.text == "最终回复"
    notices = [p["text"] for k, p in events if k == "notice"]
    assert any("备用模型" in t for t in notices)


def test_redact_log_text_strips_secrets() -> None:
    raw = (
        'Authorization: Bearer sk-or-v1-abcdefghijklmnop '
        'api_key="sk-secret-value-999" token=sk-abcdefg'
    )
    scrubbed = redact_log_text(raw)
    assert "sk-or-v1-abcdefghijklmnop" not in scrubbed
    assert "sk-secret-value-999" not in scrubbed
    assert "Bearer ***" in scrubbed or "bearer ***" in scrubbed.lower()
    assert "sk-***" in scrubbed


def test_file_logging_redacts_on_emit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    log_root = tmp_path / "home"
    monkeypatch.setattr(Path, "home", staticmethod(lambda: log_root))
    # reset module flag
    import lingshu.llm as llm_mod

    llm_mod._file_logging_ready = False
    # drop existing handlers on lingshu logger
    logger = logging.getLogger("lingshu")
    logger.handlers.clear()

    ensure_lingshu_file_logging()
    logging.getLogger("lingshu.llm").warning(
        "fail Authorization: Bearer sk-leak-should-not-appear err"
    )
    for h in list(logger.handlers):
        h.flush()

    log_path = log_root / ".lingshu" / "logs" / "lingshu.log"
    assert log_path.is_file()
    text = log_path.read_text(encoding="utf-8")
    assert "sk-leak-should-not-appear" not in text
    assert "Bearer ***" in text or "sk-***" in text
