"""OpenAI 兼容 Chat Completions + 工具调用。"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from lingshu.config import Settings
from lingshu.ssl_trust import httpx_verify_arg

_SSL_HINT = (
    "HTTPS 证书校验失败。若使用公司代理（HTTP_PROXY/HTTPS_PROXY）做 SSL 检查，"
    "请确认企业根证书已安装到系统信任库；灵枢会优先使用操作系统证书。"
)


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
    ) -> ChatResult: ...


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


class OpenAICompatClient:
    """OpenAI 兼容接口客户端（官方 / Azure 反代 / Ollama / vLLM 等）。"""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        # httpx 0.27+ 支持把 ssl.SSLContext 传给 verify=；优先 OS 信任库
        self.client = httpx.Client(timeout=120.0, verify=httpx_verify_arg())

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        on_text: Callable[[str], None] | None = None,
    ) -> ChatResult:
        url = f"{self.settings.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.settings.api_key}",
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "model": self.settings.model,
            "messages": messages,
            "stream": True,
        }
        if tools:
            payload["tools"] = tools

        content_chunks: list[str] = []
        tool_calls_data: dict[int, dict] = {}
        try:
            with self.client.stream("POST", url, json=payload, headers=headers) as resp:
                if resp.status_code != 200:
                    # Streaming responses cannot use .text until the body is read;
                    # accessing .text raises ResponseNotRead and surfaces as a
                    # cryptic assistant error in the UI.
                    error_body = resp.read()
                    if isinstance(error_body, bytes):
                        error_text = error_body.decode("utf-8", errors="replace")
                    else:
                        error_text = str(error_body or "")
                    raise LLMError(f"HTTP {resp.status_code}: {error_text.strip() or '(empty body)'}")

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


def scripted_write_hello() -> LLMClient:
    """Mock 模型：脚本化返回 write_file hello.txt。"""

    class ScriptedClient:
        def chat(
            self,
            messages: list[dict[str, Any]],
            tools: list[dict[str, Any]] | None = None,
            on_text: Callable[[str], None] | None = None,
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
