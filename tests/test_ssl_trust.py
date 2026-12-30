"""系统信任库 / truststore 辅助与 LLM httpx 客户端初始化。"""

from __future__ import annotations

import ssl
from unittest.mock import MagicMock, patch

import httpx
import pytest

from lingshu.config import Settings
from lingshu.llm import LLMError, OpenAICompatClient, _looks_like_ssl_error
from lingshu import ssl_trust


def test_build_ssl_context_uses_truststore_when_available() -> None:
    ctx = ssl_trust.build_ssl_context()
    assert ctx is not None
    assert isinstance(ctx, ssl.SSLContext)
    # truststore 包装的上下文仍是 PROTOCOL_TLS_CLIENT 系
    assert ctx.protocol in {ssl.PROTOCOL_TLS_CLIENT, ssl.PROTOCOL_TLS}


def test_build_ssl_context_falls_back_when_truststore_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    import builtins

    real_import = builtins.__import__

    def _fake_import(name, *args, **kwargs):
        if name == "truststore" or name.startswith("truststore."):
            raise ImportError("simulated missing truststore")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _fake_import)
    assert ssl_trust.build_ssl_context() is None
    assert ssl_trust.httpx_verify_arg() is True


def test_build_ssl_context_falls_back_on_truststore_error(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = MagicMock()
    fake.SSLContext.side_effect = RuntimeError("boom")
    monkeypatch.setitem(__import__("sys").modules, "truststore", fake)
    assert ssl_trust.build_ssl_context() is None
    assert ssl_trust.httpx_verify_arg() is True


def test_configure_system_truststore_idempotent(monkeypatch: pytest.MonkeyPatch) -> None:
    ssl_trust._injected = False  # noqa: SLF001 — 测试重置模块状态
    calls: list[int] = []

    class FakeTruststore:
        @staticmethod
        def inject_into_ssl() -> None:
            calls.append(1)

    monkeypatch.setitem(__import__("sys").modules, "truststore", FakeTruststore)
    assert ssl_trust.configure_system_truststore() is True
    assert ssl_trust.configure_system_truststore() is True
    assert calls == [1]


def test_configure_system_truststore_graceful_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    ssl_trust._injected = False  # noqa: SLF001
    fake = MagicMock()
    fake.inject_into_ssl.side_effect = OSError("no os store")
    monkeypatch.setitem(__import__("sys").modules, "truststore", fake)
    assert ssl_trust.configure_system_truststore() is False
    assert ssl_trust._injected is False  # noqa: SLF001


def test_openai_client_uses_verify_from_trust_helper(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    sentinel = ssl.create_default_context()
    monkeypatch.setattr("lingshu.llm.httpx_verify_arg", lambda: sentinel)
    captured: dict[str, object] = {}

    class FakeClient:
        def __init__(self, *args, **kwargs):
            captured.update(kwargs)

        def close(self) -> None:
            pass

    monkeypatch.setattr(httpx, "Client", FakeClient)
    settings = Settings(workdir=tmp_path, model="m", api_key="k", base_url="https://example.test/v1")
    client = OpenAICompatClient(settings)
    timeout = captured["timeout"]
    assert isinstance(timeout, httpx.Timeout)
    assert timeout.connect == 15.0
    assert timeout.read == 45.0
    assert captured["verify"] is sentinel
    assert client.client is not None


def test_openai_client_default_verify_when_no_truststore(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("lingshu.llm.httpx_verify_arg", lambda: True)
    captured: dict[str, object] = {}

    class FakeClient:
        def __init__(self, *args, **kwargs):
            captured.update(kwargs)

    monkeypatch.setattr(httpx, "Client", FakeClient)
    settings = Settings(workdir=tmp_path, model="m", api_key="k", base_url="https://example.test/v1")
    OpenAICompatClient(settings)
    assert captured["verify"] is True


def test_ssl_error_hint_is_chinese() -> None:
    assert _looks_like_ssl_error(
        Exception("[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: self-signed certificate")
    )
    assert not _looks_like_ssl_error(Exception("connection refused"))

    settings = Settings(
        workdir=".",
        model="m",
        api_key="k",
        base_url="https://example.test/v1",
    )
    client = OpenAICompatClient(settings)

    class BoomStream:
        def __enter__(self):
            raise httpx.ConnectError(
                "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: self-signed certificate in certificate chain"
            )

        def __exit__(self, *args):
            return False

    client.client = MagicMock()
    client.client.stream.return_value = BoomStream()
    with pytest.raises(LLMError) as ei:
        client.chat([{"role": "user", "content": "hi"}])
    msg = str(ei.value)
    assert "证书" in msg or "代理" in msg
    assert "verify=False" not in msg.lower()


def test_packaging_spec_collects_truststore() -> None:
    from pathlib import Path

    spec = Path(__file__).resolve().parents[1] / "packaging" / "windows" / "lingshu.spec"
    text = spec.read_text(encoding="utf-8")
    assert 'collect_submodules("truststore")' in text
    assert '"truststore"' in text


def test_pyproject_lists_truststore_and_version() -> None:
    from pathlib import Path

    from lingshu import __version__

    text = (Path(__file__).resolve().parents[1] / "pyproject.toml").read_text(encoding="utf-8")
    assert 'version = "0.5.4"' in text
    assert "truststore>=0.10" in text
    assert __version__ == "0.5.4"
