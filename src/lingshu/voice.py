"""语音转写：OpenAI 兼容 /audio/transcriptions + 配置持久化。

API Key 脱敏展示、绝不入日志。Windows 子进程必须无窗口。
"""

from __future__ import annotations

import json
import logging
import mimetypes
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from lingshu.mcp_client import is_masked_secret, mask_secret
from lingshu.procutil import windows_no_window_kwargs
from lingshu.redact import redact_text

DEFAULT_PATH = Path.home() / ".lingshu" / "voice.json"
_logger = logging.getLogger("lingshu.voice")


def _atomic_write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        tmp.chmod(0o600)
    except OSError:
        pass
    tmp.replace(path)


@dataclass
class VoiceSettings:
    backend: str = "openai"  # openai | browser
    base_url: str = ""
    model: str = "whisper-1"
    api_key: str = ""
    use_provider_credentials: bool = True
    browser_fallback: bool = True

    def public_dict(self) -> dict[str, Any]:
        return {
            "backend": self.backend,
            "base_url": self.base_url,
            "model": self.model,
            "api_key_masked": mask_secret(self.api_key) if self.api_key else "",
            "has_api_key": bool(self.api_key.strip()),
            "use_provider_credentials": self.use_provider_credentials,
            "browser_fallback": self.browser_fallback,
        }

    def as_dict(self) -> dict[str, Any]:
        return {
            "backend": self.backend,
            "base_url": self.base_url,
            "model": self.model,
            "api_key": self.api_key,
            "use_provider_credentials": self.use_provider_credentials,
            "browser_fallback": self.browser_fallback,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "VoiceSettings":
        if not isinstance(data, dict):
            return cls()
        backend = str(data.get("backend") or "openai").strip().lower()
        if backend not in {"openai", "browser"}:
            backend = "openai"
        return cls(
            backend=backend,
            base_url=str(data.get("base_url") or "").rstrip("/"),
            model=str(data.get("model") or "whisper-1"),
            api_key=str(data.get("api_key") or ""),
            use_provider_credentials=bool(data.get("use_provider_credentials", True)),
            browser_fallback=bool(data.get("browser_fallback", True)),
        )


class VoiceStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path else DEFAULT_PATH
        self.settings = VoiceSettings()
        self._lock = threading.RLock()
        self.load()

    def load(self) -> None:
        with self._lock:
            if not self.path.is_file():
                self.settings = VoiceSettings()
                return
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                self.settings = VoiceSettings()
                return
            self.settings = VoiceSettings.from_dict(data if isinstance(data, dict) else {})

    def save(self) -> None:
        with self._lock:
            _atomic_write(self.path, self.settings.as_dict())

    def update(self, data: dict[str, Any], *, previous_key: str | None = None) -> dict[str, Any]:
        with self._lock:
            s = self.settings
            if "backend" in data and data["backend"] is not None:
                backend = str(data["backend"]).strip().lower()
                if backend not in {"openai", "browser"}:
                    raise ValueError("backend 必须是 openai 或 browser")
                s.backend = backend
            if "base_url" in data and data["base_url"] is not None:
                s.base_url = str(data["base_url"]).rstrip("/")
            if "model" in data and data["model"] is not None:
                s.model = str(data["model"] or "whisper-1")
            if "use_provider_credentials" in data and data["use_provider_credentials"] is not None:
                s.use_provider_credentials = bool(data["use_provider_credentials"])
            if "browser_fallback" in data and data["browser_fallback"] is not None:
                s.browser_fallback = bool(data["browser_fallback"])
            if "api_key" in data and data["api_key"] is not None:
                key = str(data["api_key"])
                if not key.strip():
                    pass  # 留空表示不修改
                elif is_masked_secret(key, previous_key or s.api_key):
                    pass
                else:
                    s.api_key = key.strip()
            self.save()
            return s.public_dict()


def resolve_credentials(
    settings: VoiceSettings,
    *,
    provider_base_url: str = "",
    provider_api_key: str = "",
) -> tuple[str, str, str]:
    """返回 (base_url, api_key, model)。"""
    model = settings.model or "whisper-1"
    if settings.use_provider_credentials:
        base = (settings.base_url or provider_base_url or "").rstrip("/")
        key = settings.api_key or provider_api_key or ""
    else:
        base = (settings.base_url or "").rstrip("/")
        key = settings.api_key or ""
    return base, key, model


def transcribe_openai_compatible(
    audio_bytes: bytes,
    *,
    filename: str = "audio.webm",
    base_url: str,
    api_key: str,
    model: str = "whisper-1",
    timeout: float = 60.0,
) -> dict[str, Any]:
    """调用 OpenAI 兼容 ``/audio/transcriptions``。"""
    if not audio_bytes:
        return {"ok": False, "error": "录音数据为空"}
    if not base_url:
        return {
            "ok": False,
            "error": "未配置语音转写接口，请到「设置 > 语音」填写 Base URL，或启用复用现有供应商",
        }
    if not api_key:
        return {
            "ok": False,
            "error": "未配置语音转写 API Key，请到「设置 > 语音」配置",
        }
    url = base_url.rstrip("/") + "/audio/transcriptions"
    # 绝不把 key 写入日志
    _logger.info("voice transcription request model=%s bytes=%s", model, len(audio_bytes))
    mime = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    try:
        with httpx.Client(timeout=timeout) as client:
            files = {"file": (filename, audio_bytes, mime)}
            data = {"model": model}
            headers = {"Authorization": f"Bearer {api_key}"}
            resp = client.post(url, headers=headers, data=data, files=files)
        if resp.status_code >= 400:
            return {
                "ok": False,
                "error": redact_text(f"转写接口 HTTP {resp.status_code}: {resp.text[:200]}"),
            }
        payload = resp.json() if resp.content else {}
        text = ""
        if isinstance(payload, dict):
            text = str(payload.get("text") or "")
        return {"ok": True, "text": text, "backend": "openai"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": redact_text(str(exc))[:300]}


def write_temp_audio(audio_bytes: bytes, suffix: str = ".webm") -> Path:
    """写入临时音频文件（供本地工具）；调用方负责清理。"""
    # windows_no_window_kwargs 在此模块导入以确保打包纳入依赖图
    _ = windows_no_window_kwargs
    fd, name = tempfile.mkstemp(prefix="lingshu-voice-", suffix=suffix)
    path = Path(name)
    try:
        import os

        os.close(fd)
        path.write_bytes(audio_bytes)
    except Exception:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return path
