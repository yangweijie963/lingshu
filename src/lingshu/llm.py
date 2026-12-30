"""OpenAI 兼容 Chat Completions + 工具调用。"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, Protocol

import httpx

from lingshu.config import Settings
from lingshu.ssl_trust import httpx_verify_arg

_SSL_HINT = (
    "HTTPS 证书校验失败。若使用公司代理（HTTP_PROXY/HTTPS_PROXY）做 SSL 检查，"
    "请确认企业根证书已安装到系统信任库；灵枢会优先使用操作系统证书。"
)

# OpenRouter 免费路由在带 tools 时，常因无可用工具端点 / 限流返回 4xx。
# 专用 toolcall 与明确声明 tools 的 :free 模型作为兜底。
_OPENROUTER_TOOL_FALLBACKS = (
    "scaledown/toolcall:free",
    "scaledown/toolcall-fast:free",
    "z-ai/glm-5.3:free",
    "nvidia/nemotron-3-ultra-550b-a55b:free",
    "google/gemma-4-31b-it:free",
)

# OpenRouter：`models` 数组最多 3 项，超出直接 HTTP 400。
OPENROUTER_MODELS_MAX = 3

# 非可原地重试的客户端错误（即使文案含 temporarily 也不原地重试）。
_NON_RETRYABLE_CLIENT_STATUS = frozenset({400, 401, 403, 404, 422})

_logger = logging.getLogger("lingshu.llm")
_file_logging_ready = False


class LLMError(Exception):
    """LLM 请求失败。"""


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str


@dataclass
class ChatResult:
    content: str
    tool_calls: list[ToolCall]


class LLMClient(Protocol):
    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        on_text: Callable[[str], None] | None = None,
        on_status: Callable[[str], None] | None = None,
    ) -> ChatResult: ...


def ensure_lingshu_file_logging() -> None:
    """在 ``~/.lingshu/logs/lingshu.log`` 挂载脱敏滚动日志（幂等）。"""
    global _file_logging_ready
    if _file_logging_ready:
        return
    root = logging.getLogger("lingshu")
    for h in root.handlers:
        if getattr(h, "_lingshu_rotating", False):
            _file_logging_ready = True
            return
    try:
        log_dir = Path.home() / ".lingshu" / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            log_dir / "lingshu.log",
            maxBytes=2 * 1024 * 1024,
            backupCount=3,
            encoding="utf-8",
        )
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
        )
        handler.addFilter(_RedactLogFilter())
        handler._lingshu_rotating = True  # type: ignore[attr-defined]
        root.addHandler(handler)
        if root.level == logging.NOTSET:
            root.setLevel(logging.INFO)
        _file_logging_ready = True
    except OSError:
        # 日志失败不影响主流程
        pass


def redact_log_text(text: str) -> str:
    """脱敏 API Key / Bearer / sk- token，避免写入磁盘。"""
    if not text:
        return text
    out = text
    out = re.sub(r"(?i)(authorization\s*[:=]\s*bearer\s+)\S+", r"\1***", out)
    out = re.sub(r"(?i)(bearer\s+)[A-Za-z0-9._\-]+", r"\1***", out)
    out = re.sub(r"(?i)\bsk-[A-Za-z0-9\-_]{4,}\b", "sk-***", out)
    out = re.sub(
        r'(?i)("?(?:api[_-]?key|token|authorization)"?\s*[:=]\s*")[^"]+(")',
        r"\1***\2",
        out,
    )
    return out


class _RedactLogFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            record.msg = redact_log_text(str(record.msg))
            if record.args:
                if isinstance(record.args, dict):
                    record.args = {
                        k: redact_log_text(str(v)) if isinstance(v, str) else v
                        for k, v in record.args.items()
                    }
                elif isinstance(record.args, tuple):
                    record.args = tuple(
                        redact_log_text(a) if isinstance(a, str) else a for a in record.args
                    )
        except Exception:
            pass
        return True


def _env_float(name: str, default: float) -> float:
    raw = (os.environ.get(name) or "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def httpx_timeout_from_env() -> httpx.Timeout:
    """可被环境变量覆盖的超时：连接默认 15s，读 45s。"""
    connect = _env_float("LINGSHU_LLM_CONNECT_TIMEOUT", 15.0)
    read = _env_float("LINGSHU_LLM_READ_TIMEOUT", 45.0)
    write = _env_float("LINGSHU_LLM_WRITE_TIMEOUT", 30.0)
    pool = _env_float("LINGSHU_LLM_POOL_TIMEOUT", 15.0)
    return httpx.Timeout(connect=connect, read=read, write=write, pool=pool)


def _looks_like_ssl_error(exc: BaseException) -> bool:
    text = str(exc).lower()
    markers = (
        "certificate_verify_failed",
        "ssl:",
        "sslcertverificationerror",
        "certificate verify failed",
        "self-signed certificate",
    )
    return any(m in text for m in markers)


def _is_openrouter(base_url: str) -> bool:
    return "openrouter.ai" in (base_url or "").lower()


def _sanitize_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Normalize message payloads for strict OpenAI-compatible providers.

    Some free/OpenRouter backends reject assistant messages with ``content: null``
    even when ``tool_calls`` are present. Prefer empty string.
    """
    cleaned: list[dict[str, Any]] = []
    for raw in messages:
        msg = dict(raw)
        if msg.get("role") == "assistant" and msg.get("content") is None:
            msg["content"] = ""
        cleaned.append(msg)
    return cleaned


def _looks_like_tool_route_error(status: int, body: str) -> bool:
    text = (body or "").lower()
    if status not in {400, 404, 422}:
        return False
    markers = (
        "no endpoints found that support tool use",
        "filter by tool compatibility",
        "tool use",
        "tool calling",
        "function calling",
        "supported_parameters",
        "does not support tools",
        "tools are not supported",
        "tool_calls",
        "models' array must have",
        "models array must have",
    )
    return any(m in text for m in markers)


def _looks_like_transient_error(status: int, body: str = "") -> bool:
    """是否可对**同一策略**原地有限重试。

    HTTP 400/401/403/404/422 等客户端错误即使文案含 ``temporarily`` 也不得原地重试。
    """
    if status in _NON_RETRYABLE_CLIENT_STATUS:
        return False
    if status in {408, 429, 500, 502, 503, 504}:
        return True
    if 400 <= status < 500:
        return False
    # status==0 多为传输层错误文案；仅在此用启发式
    text = (body or "").lower()
    return any(
        m in text
        for m in (
            "rate limit",
            "temporar",
            "overloaded",
            "capacity",
            "try again",
        )
    )


def _looks_like_timeout_error(message: str | BaseException) -> bool:
    text = str(message).lower()
    return any(
        m in text
        for m in (
            "timed out",
            "timeout",
            "read operation timed out",
            "connect timeout",
            "readtimeout",
            "connecttimeout",
        )
    )


def _decode_error_body(raw: bytes | str | None) -> str:
    if raw is None:
        return ""
    if isinstance(raw, bytes):
        return raw.decode("utf-8", errors="replace")
    return str(raw)


def _tool_fallbacks_for(model: str) -> list[str]:
    out: list[str] = []
    for mid in _OPENROUTER_TOOL_FALLBACKS:
        if mid != model and mid not in out:
            out.append(mid)
    return out


def _cap_openrouter_models(models: list[str], *, limit: int = OPENROUTER_MODELS_MAX) -> list[str]:
    """严格截断 OpenRouter ``models`` 数组，最多 ``limit``（默认 3）项。"""
    capped: list[str] = []
    for mid in models:
        if not mid or mid in capped:
            continue
        capped.append(mid)
        if len(capped) >= limit:
            break
    return capped


def _status_from_llm_error(message: str) -> int:
    text = message or ""
    if text.startswith("HTTP "):
        parts = text.split(":", 1)[0].split()
        if len(parts) >= 2 and parts[1].isdigit():
            return int(parts[1])
    return 0


def _emit_status(on_status: Callable[[str], None] | None, message: str) -> None:
    if not on_status or not message:
        return
    try:
        on_status(message)
    except Exception:
        pass


class OpenAICompatClient:
    """OpenAI 兼容接口客户端（官方 / Azure 反代 / Ollama / vLLM / OpenRouter 等）。"""

    def __init__(self, settings: Settings, *, timeout: httpx.Timeout | float | None = None) -> None:
        self.settings = settings
        ensure_lingshu_file_logging()
        if timeout is None:
            timeout = httpx_timeout_from_env()
        # httpx 0.27+ 支持把 ssl.SSLContext 传给 verify=；优先 OS 信任库
        self.client = httpx.Client(timeout=timeout, verify=httpx_verify_arg())

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        on_text: Callable[[str], None] | None = None,
        on_status: Callable[[str], None] | None = None,
    ) -> ChatResult:
        headers = self._headers()
        safe_messages = _sanitize_messages(messages)
        strategies: list[dict[str, Any]] = [
            {"force_tool_models": False, "stream": True, "label": "主模型"},
        ]
        if tools and _is_openrouter(self.settings.base_url):
            # openrouter/free（及其他 :free）常因工具端点不足失败 → 强制 toolcall 兜底。
            strategies.append(
                {"force_tool_models": True, "stream": True, "label": "工具兼容备用模型"}
            )
            # 少数免费端点对流式 tool_calls 支持差：再以非流式重试一次。
            strategies.append(
                {
                    "force_tool_models": True,
                    "stream": False,
                    "label": "非流式备用模型",
                }
            )

        last_error: LLMError | None = None
        t0 = time.monotonic()
        for strategy_index, strategy in enumerate(strategies):
            payload = self._build_payload(
                safe_messages,
                tools,
                force_tool_models=bool(strategy["force_tool_models"]),
                stream=bool(strategy["stream"]),
            )
            models_field = payload.get("models") or []
            _logger.info(
                "llm request strategy=%s model=%s models=%s stream=%s",
                strategy.get("label"),
                payload.get("model"),
                models_field,
                payload.get("stream"),
            )
            # 同一策略仅对真正的临时错误（429/5xx）有限重试；超时/404 等切下一策略。
            max_attempts = 3 if tools else 2
            for attempt in range(max_attempts):
                try:
                    if payload.get("stream"):
                        result = self._chat_stream(payload, headers, on_text=on_text)
                    else:
                        result = self._chat_once(payload, headers, on_text=on_text)
                    _logger.info(
                        "llm ok strategy=%s elapsed=%.1fs",
                        strategy.get("label"),
                        time.monotonic() - t0,
                    )
                    return result
                except LLMError as exc:
                    last_error = exc
                    msg = str(exc)
                    status = _status_from_llm_error(msg)
                    body = msg
                    is_timeout = _looks_like_timeout_error(msg)
                    _logger.warning(
                        "llm error strategy=%s status=%s attempt=%s/%s timeout=%s elapsed=%.1fs err=%s",
                        strategy.get("label"),
                        status,
                        attempt + 1,
                        max_attempts,
                        is_timeout,
                        time.monotonic() - t0,
                        redact_log_text(msg[:500]),
                    )

                    # 超时：不原地空等重试，切下一套兜底方案
                    if is_timeout:
                        if strategy_index + 1 < len(strategies):
                            _emit_status(
                                on_status,
                                "当前模型响应较慢，正在切换备用模型…",
                            )
                            break
                        raise LLMError(
                            "请求超时：模型长时间无响应。已尝试备用方案仍失败，"
                            "请稍后重试或更换模型。"
                        ) from exc

                    if _looks_like_transient_error(status, body) and attempt + 1 < max_attempts:
                        _emit_status(on_status, "请求遇到临时限流，正在重试…")
                        time.sleep(0.4 * (2**attempt))
                        continue

                    # 工具路由 / 部分 4xx：换下一策略（专用 tool 模型或非流式）。
                    # 401/403 等鉴权错误立即失败，避免无意义重试。
                    can_switch = (
                        strategy_index + 1 < len(strategies)
                        and tools
                        and (
                            _looks_like_tool_route_error(status, body)
                            or status in {400, 404, 422, 502, 503}
                            or is_timeout
                        )
                    )
                    if can_switch:
                        if status in _NON_RETRYABLE_CLIENT_STATUS or status in {502, 503}:
                            _emit_status(
                                on_status,
                                "当前模型不可用，正在切换备用模型…",
                            )
                        else:
                            _emit_status(
                                on_status,
                                "当前模型响应较慢，正在切换备用模型…",
                            )
                        break
                    if status in {401, 403}:
                        raise
                    raise
        assert last_error is not None
        raise last_error

    def _headers(self) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self.settings.api_key}",
            "Content-Type": "application/json",
        }
        if _is_openrouter(self.settings.base_url):
            # OpenRouter 建议带上应用标识；部分免费端点对缺失 header 更苛刻。
            headers["HTTP-Referer"] = "https://github.com/yangweijie963/lingshu"
            headers["X-Title"] = "Lingshu"
        return headers

    def _build_payload(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None,
        *,
        force_tool_models: bool,
        stream: bool,
    ) -> dict[str, Any]:
        model = self.settings.model
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "stream": stream,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        if tools and _is_openrouter(self.settings.base_url):
            # 只路由到真正支持本次参数（含 tools）的上游，避免静默丢掉 tools。
            payload["provider"] = {"require_parameters": True}
            fallbacks = _tool_fallbacks_for(model)
            if force_tool_models and fallbacks:
                payload["model"] = fallbacks[0]
                rest = _cap_openrouter_models(fallbacks[1:])
                if rest:
                    payload["models"] = rest
            elif model == "openrouter/free" or str(model).endswith(":free"):
                # 主模型仍用用户选择；同时挂上 tool 能力更稳的免费兜底（最多 3 个）。
                capped = _cap_openrouter_models(fallbacks)
                if capped:
                    payload["models"] = capped
            # 防御：任何分支 models 都不超过上限
            if "models" in payload:
                payload["models"] = _cap_openrouter_models(list(payload["models"]))
        return payload

    def _chat_stream(
        self,
        payload: dict[str, Any],
        headers: dict[str, str],
        *,
        on_text: Callable[[str], None] | None,
    ) -> ChatResult:
        url = f"{self.settings.base_url}/chat/completions"
        content_chunks: list[str] = []
        tool_calls_data: dict[int, dict] = {}
        try:
            with self.client.stream("POST", url, json=payload, headers=headers) as resp:
                if resp.status_code != 200:
                    # Streaming responses cannot use .text until the body is read;
                    # accessing .text raises ResponseNotRead and surfaces as a
                    # cryptic assistant error in the UI.
                    error_text = _decode_error_body(resp.read())
                    raise LLMError(
                        f"HTTP {resp.status_code}: {error_text.strip() or '(empty body)'}"
                    )

                for line in resp.iter_lines():
                    if not line.startswith("data: "):
                        continue
                    data_str = line[6:]
                    if data_str.strip() == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data_str)
                    except json.JSONDecodeError:
                        continue

                    # OpenRouter may embed an error object inside an SSE frame.
                    if isinstance(chunk, dict) and chunk.get("error"):
                        err = chunk.get("error")
                        if isinstance(err, dict):
                            raise LLMError(
                                f"HTTP {err.get('code') or 400}: {err.get('message') or err}"
                            )
                        raise LLMError(f"HTTP 400: {err}")

                    choices = chunk.get("choices", [])
                    if not choices:
                        continue
                    delta = choices[0].get("delta", {})

                    if "content" in delta and delta["content"]:
                        piece = delta["content"]
                        content_chunks.append(piece)
                        if on_text:
                            # 允许回调抛出中断异常并立刻结束流
                            on_text(piece)

                    if "tool_calls" in delta:
                        for tc_delta in delta["tool_calls"]:
                            idx = tc_delta.get("index", 0)
                            if idx not in tool_calls_data:
                                tool_calls_data[idx] = {
                                    "id": "",
                                    "name": "",
                                    "arguments": "",
                                }
                            if "id" in tc_delta:
                                tool_calls_data[idx]["id"] = tc_delta["id"]
                            if "function" in tc_delta:
                                func = tc_delta["function"]
                                if "name" in func:
                                    tool_calls_data[idx]["name"] = func["name"]
                                if "arguments" in func:
                                    tool_calls_data[idx]["arguments"] += func["arguments"]

        except LLMError:
            raise
        except httpx.TimeoutException as exc:
            if _looks_like_ssl_error(exc):
                raise LLMError(f"{_SSL_HINT} 原始错误: {exc}") from exc
            raise LLMError(f"请求失败: The read operation timed out") from exc
        except httpx.HTTPError as exc:
            if _looks_like_ssl_error(exc):
                raise LLMError(f"{_SSL_HINT} 原始错误: {exc}") from exc
            raise LLMError(f"请求失败: {exc}") from exc
        except Exception as exc:
            # Never surface raw httpx streaming internals (e.g. ResponseNotRead) as the reply.
            msg = str(exc)
            if "without having called" in msg and "read()" in msg:
                raise LLMError(
                    "模型流式响应读取失败：请重试。若持续出现，请检查 Base URL / API Key / 模型是否可用。"
                ) from exc
            raise LLMError(f"模型请求异常: {exc}") from exc

        content = "".join(content_chunks)
        tool_calls = [
            ToolCall(id=data["id"], name=data["name"], arguments=data["arguments"])
            for data in tool_calls_data.values()
        ]
        return ChatResult(content=content, tool_calls=tool_calls)

    def _chat_once(
        self,
        payload: dict[str, Any],
        headers: dict[str, str],
        *,
        on_text: Callable[[str], None] | None,
    ) -> ChatResult:
        url = f"{self.settings.base_url}/chat/completions"
        body = dict(payload)
        body["stream"] = False
        try:
            resp = self.client.post(url, json=body, headers=headers)
        except httpx.TimeoutException as exc:
            if _looks_like_ssl_error(exc):
                raise LLMError(f"{_SSL_HINT} 原始错误: {exc}") from exc
            raise LLMError(f"请求失败: The read operation timed out") from exc
        except httpx.HTTPError as exc:
            if _looks_like_ssl_error(exc):
                raise LLMError(f"{_SSL_HINT} 原始错误: {exc}") from exc
            raise LLMError(f"请求失败: {exc}") from exc

        if resp.status_code != 200:
            raise LLMError(
                f"HTTP {resp.status_code}: {(resp.text or '').strip() or '(empty body)'}"
            )
        try:
            data = resp.json()
        except json.JSONDecodeError as exc:
            raise LLMError(f"模型返回了无法解析的 JSON：{resp.text[:300]}") from exc

        if isinstance(data, dict) and data.get("error"):
            err = data.get("error")
            if isinstance(err, dict):
                raise LLMError(f"HTTP {err.get('code') or 400}: {err.get('message') or err}")
            raise LLMError(f"HTTP 400: {err}")

        choices = data.get("choices") if isinstance(data, dict) else None
        if not choices:
            raise LLMError("模型返回缺少 choices")
        message = choices[0].get("message") or {}
        content = message.get("content") or ""
        if content and on_text:
            on_text(content)

        tool_calls: list[ToolCall] = []
        for raw in message.get("tool_calls") or []:
            func = raw.get("function") or {}
            tool_calls.append(
                ToolCall(
                    id=str(raw.get("id") or ""),
                    name=str(func.get("name") or ""),
                    arguments=func.get("arguments")
                    if isinstance(func.get("arguments"), str)
                    else json.dumps(func.get("arguments") or {}, ensure_ascii=False),
                )
            )
        return ChatResult(content=content, tool_calls=tool_calls)


def scripted_write_hello() -> LLMClient:
    """Mock 模型：脚本化返回 write_file hello.txt。"""

    class ScriptedClient:
        def chat(
            self,
            messages: list[dict[str, Any]],
            tools: list[dict[str, Any]] | None = None,
            on_text: Callable[[str], None] | None = None,
            on_status: Callable[[str], None] | None = None,
        ) -> ChatResult:
            # 以最后一条是否为用户消息判断是否首次调工具，避免第二次任务不再写文件
            last = messages[-1] if messages else {}
            if last.get("role") == "user":
                args = json.dumps({"path": "hello.txt", "content": "你好，世界！\n"}, ensure_ascii=False)
                return ChatResult(
                    content="",
                    tool_calls=[ToolCall(id="call_mock_1", name="write_file", arguments=args)],
                )
            text = "已创建 hello.txt。"
            if on_text:
                on_text(text)
            return ChatResult(content=text, tool_calls=[])

    return ScriptedClient()
