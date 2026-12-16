"""电脑端原生窗口：主线程启动、关闭后停服务、不回退浏览器。"""

from __future__ import annotations

import socket
import threading
import types
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from lingshu.config import Settings
from lingshu.desktop import (
    DesktopWindowError,
    open_desktop_window,
    run_desktop,
)
from lingshu.hub import LingshuHub
from lingshu.pairing import PairingStore


def _hub(tmp_path: Path) -> LingshuHub:
    settings = Settings(workdir=tmp_path, model="mock-model", api_key="")
    pairing = PairingStore(path=tmp_path / "companion.json")
    return LingshuHub(settings, mock=True, pairing=pairing)


def test_open_desktop_window_runs_webview_on_calling_thread(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, bool]] = []

    fake = types.SimpleNamespace(
        create_window=lambda *a, **k: calls.append(
            ("create", threading.current_thread() is threading.main_thread())
        ),
        start=lambda: calls.append(
            ("start", threading.current_thread() is threading.main_thread())
        ),
    )
    monkeypatch.setitem(__import__("sys").modules, "webview", fake)

    result = open_desktop_window("http://127.0.0.1:17820/app/")
    assert result == "webview"
    assert calls == [("create", True), ("start", True)]


def test_open_desktop_window_rejects_non_main_thread(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = types.SimpleNamespace(
        create_window=MagicMock(),
        start=MagicMock(),
    )
    monkeypatch.setitem(__import__("sys").modules, "webview", fake)

    errors: list[BaseException] = []

    def _target() -> None:
        try:
            open_desktop_window("http://127.0.0.1:9/app/")
        except BaseException as exc:  # noqa: BLE001 — 断言用
            errors.append(exc)

    t = threading.Thread(target=_target)
    t.start()
    t.join(timeout=5)
    assert len(errors) == 1
    assert isinstance(errors[0], DesktopWindowError)
    assert "主线程" in str(errors[0])
    fake.create_window.assert_not_called()
    fake.start.assert_not_called()


def test_open_desktop_window_requires_webview(monkeypatch: pytest.MonkeyPatch) -> None:
    import builtins
    import sys

    monkeypatch.delitem(sys.modules, "webview", raising=False)
    real_import = builtins.__import__

    def _guard(name, *args, **kwargs):
        if name == "webview" or name.startswith("webview."):
            raise ImportError("no webview")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _guard)
    with pytest.raises(DesktopWindowError, match="pywebview"):
        open_desktop_window("http://127.0.0.1:9/app/")


def test_run_desktop_shuts_down_port_after_window_closes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    hub = _hub(tmp_path)
    seen: dict[str, object] = {}

    def _fake_open(url: str) -> str:
        # 窗口仍开着时，本地端口应可连
        host, port = "127.0.0.1", int(url.split(":")[2].split("/")[0])
        seen["port"] = port
        with socket.create_connection((host, port), timeout=1.0):
            pass
        return "webview"

    monkeypatch.setattr("lingshu.desktop.open_desktop_window", _fake_open)
    run_desktop(hub, host="127.0.0.1", port=0, open_ui=True)

    port = int(seen["port"])  # type: ignore[arg-type]
    with pytest.raises(OSError):
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            pass


def test_run_desktop_no_open_still_serves_until_interrupt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    hub = _hub(tmp_path)
    opened = {"n": 0}

    def _fake_open(url: str) -> str:
        opened["n"] += 1
        return "webview"

    monkeypatch.setattr("lingshu.desktop.open_desktop_window", _fake_open)

    # 模拟用户很快 Ctrl+C
    joins = {"n": 0}
    real_join = threading.Thread.join

    def _join(self, timeout=None):  # noqa: ANN001
        joins["n"] += 1
        if joins["n"] >= 1 and self.name == "lingshu-http":
            raise KeyboardInterrupt
        return real_join(self, timeout)

    monkeypatch.setattr(threading.Thread, "join", _join)
    run_desktop(hub, host="127.0.0.1", port=0, open_ui=False)
    assert opened["n"] == 0


def test_launcher_scripts_exist_and_ascii_safe() -> None:
    """Chinese Windows WSH/cmd parse .vbs/.bat as system ANSI (often GBK).

    UTF-8 Chinese in those files causes compile/parse errors (e.g. unterminated
    string). Keep launcher *contents* pure ASCII; Chinese filenames are fine.
    """
    root = Path(__file__).resolve().parents[1]
    launchers = [
        root / "启动灵枢电脑端.vbs",
        root / "启动灵枢电脑端.bat",
    ]
    for path in launchers:
        assert path.is_file(), path.name
        raw = path.read_bytes()
        assert not raw.startswith(b"\xef\xbb\xbf"), f"{path.name} must not have UTF-8 BOM"
        try:
            text = raw.decode("ascii")
        except UnicodeDecodeError as exc:
            pytest.fail(f"{path.name} must be pure ASCII for GBK script hosts: {exc}")
        assert "pythonw.exe" in text
        assert "lingshu desktop" in text
        # No non-ASCII that would slip past a loose check
        assert all(ord(ch) < 128 for ch in text)

    vbs = (root / "启动灵枢电脑端.vbs").read_text(encoding="ascii")
    assert "WScript.Shell" in vbs
    assert "sh.Run" in vbs
    assert ", 0, True)" in vbs  # hidden window, wait for exit
