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
    _resolve_desktop_icon_path,
    _set_windows_app_user_model_id,
    apply_windows_desktop_icon,
    open_desktop_window,
    run_desktop,
)
from lingshu.hub import LingshuHub
from lingshu.pairing import PairingStore


def _hub(tmp_path: Path) -> LingshuHub:
    settings = Settings(workdir=tmp_path, model="mock-model", api_key="")
    pairing = PairingStore(path=tmp_path / "companion.json")
    return LingshuHub(settings, mock=True, pairing=pairing)


class _ShownEvent:
    def __init__(self) -> None:
        self.handlers: list = []

    def __iadd__(self, fn):  # noqa: ANN001
        self.handlers.append(fn)
        return self

    def fire(self) -> None:
        for fn in list(self.handlers):
            fn()


def test_open_desktop_window_runs_webview_on_calling_thread(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, object]] = []
    events = types.SimpleNamespace(shown=_ShownEvent())

    def _create(*_a, **_k):
        calls.append(("create", threading.current_thread() is threading.main_thread()))
        return types.SimpleNamespace(events=events)

    def _start(*_a, **kwargs):
        # 严禁 start(func=...) 轮询，否则会引入跨线程死锁风险
        assert "func" not in kwargs
        calls.append(("start", threading.current_thread() is threading.main_thread()))

    fake = types.SimpleNamespace(create_window=_create, start=_start)
    monkeypatch.setitem(__import__("sys").modules, "webview", fake)

    result = open_desktop_window("http://127.0.0.1:17820/app/")
    assert result == "webview"
    assert calls == [("create", True), ("start", True)]


def test_desktop_py_has_no_deadlock_patterns() -> None:
    src = (Path(__file__).resolve().parents[1] / "src" / "lingshu" / "desktop.py").read_text(
        encoding="utf-8"
    )
    assert "user32.SendMessageW" not in src
    assert ".SendMessageW(" not in src
    assert "_try_set_webview_form_icon" not in src
    assert "native.Icon" not in src
    assert "System.Drawing" not in src
    assert "PostMessageW" in src
    assert "webview.start(func=" not in src
    assert "webview.start()" in src


def test_resolve_desktop_icon_path_priority_and_bundled_ico(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bundled = Path(__file__).resolve().parents[1] / "src" / "lingshu" / "desktop_ui" / "lingshu.ico"
    assert bundled.is_file()
    raw = bundled.read_bytes()
    assert raw[:4] == b"\x00\x00\x01\x00"

    monkeypatch.delenv("LINGSHU_ICON_PATH", raising=False)
    monkeypatch.chdir(tmp_path)
    # cwd 无 ico → 仍应落到包内兜底
    found = _resolve_desktop_icon_path()
    assert found is not None
    assert found.is_file()
    assert found.name == "lingshu.ico"

    preferred = tmp_path / "custom.ico"
    preferred.write_bytes(b"\x00\x00\x01\x00" + b"\x00" * 8)
    monkeypatch.setenv("LINGSHU_ICON_PATH", str(preferred))
    assert _resolve_desktop_icon_path() == preferred.resolve()

    monkeypatch.delenv("LINGSHU_ICON_PATH", raising=False)
    cwd_ico = tmp_path / "lingshu.ico"
    cwd_ico.write_bytes(b"\x00\x00\x01\x00" + b"\x00" * 8)
    assert _resolve_desktop_icon_path() == cwd_ico.resolve()


def test_windows_icon_helpers_safe_off_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("lingshu.desktop.sys.platform", "linux")
    assert _set_windows_app_user_model_id() is False
    assert apply_windows_desktop_icon() is False
    assert apply_windows_desktop_icon(Path("/no/such.ico")) is False


def test_windows_icon_helpers_call_win32_apis(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import lingshu.desktop as desk

    ico = tmp_path / "lingshu.ico"
    ico.write_bytes(b"\x00\x00\x01\x00" + b"\x00" * 16)

    calls: dict[str, list] = {"load": [], "post": [], "setclass": [], "send": []}

    class _FakeUser32:
        def LoadImageW(self, *_a, **_k):
            calls["load"].append(_a)
            return 0x1111

        def PostMessageW(self, hwnd, msg, wparam, lparam):
            calls["post"].append((hwnd, msg, wparam, lparam))
            return 1

        def SendMessageW(self, hwnd, msg, wparam, lparam):
            # 若被调用即失败：零死锁方案禁止阻塞 SendMessageW
            calls["send"].append((hwnd, msg, wparam, lparam))
            raise AssertionError("SendMessageW must not be used")

        def SetClassLongPtrW(self, hwnd, idx, value):
            calls["setclass"].append((hwnd, idx, value))
            return 0

        def GetSystemMetrics(self, idx):
            return {11: 32, 12: 32, 49: 16, 50: 16}.get(idx, 16)

    fake_user32 = _FakeUser32()
    monkeypatch.setattr("lingshu.desktop.sys.platform", "win32")
    monkeypatch.setattr(desk, "_configure_win32_pointer_apis", lambda: fake_user32)

    aumid_calls: list[str] = []

    def _fake_aumid(app_id: str = desk.APP_USER_MODEL_ID) -> bool:
        aumid_calls.append(app_id)
        return True

    monkeypatch.setattr(desk, "_set_windows_app_user_model_id", _fake_aumid)
    assert desk._set_windows_app_user_model_id("Lingshu.Desktop") is True
    assert aumid_calls == ["Lingshu.Desktop"]

    keep: list = []
    ok = desk._apply_hwnd_icons(0xABCDEF, ico, keep=keep)
    assert ok is True
    assert len(calls["load"]) == 2  # big + small
    assert calls["send"] == []
    assert any(c[2] == 1 for c in calls["post"])  # ICON_BIG via PostMessageW
    assert any(c[2] == 0 for c in calls["post"])  # ICON_SMALL via PostMessageW
    assert len(calls["setclass"]) == 2
    assert keep

    # apply_windows_desktop_icon：显式 hwnd，避免 EnumWindows；无 window/native 参数
    monkeypatch.setattr(desk, "_apply_hwnd_icons", lambda *a, **k: True)
    assert apply_windows_desktop_icon(ico, hwnd=0xABCDEF, keep=[]) is True


def test_open_desktop_window_sets_aumid_and_schedules_icon_on_shown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import lingshu.desktop as desk

    order: list[str] = []
    shown = _ShownEvent()
    events = types.SimpleNamespace(shown=shown)
    scheduled: list[Path] = []

    def _aumid(app_id: str = desk.APP_USER_MODEL_ID) -> bool:
        order.append(f"aumid:{app_id}")
        return True

    def _create(*_a, **_k):
        order.append("create")
        return types.SimpleNamespace(events=events)

    def _start(*_a, **kwargs):
        assert "func" not in kwargs
        order.append("start")

    def _schedule(path: Path) -> None:
        scheduled.append(path)
        order.append("schedule")

    fake = types.SimpleNamespace(create_window=_create, start=_start)
    monkeypatch.setitem(__import__("sys").modules, "webview", fake)
    monkeypatch.setattr("lingshu.desktop.sys.platform", "win32")
    monkeypatch.setattr(desk, "_set_windows_app_user_model_id", _aumid)
    ico = Path(__file__).resolve().parents[1] / "src" / "lingshu" / "desktop_ui" / "lingshu.ico"
    monkeypatch.setattr(desk, "_resolve_desktop_icon_path", lambda: ico)
    monkeypatch.setattr(desk, "_schedule_icon_apply", _schedule)

    assert open_desktop_window("http://127.0.0.1:9/app/") == "webview"
    assert order[0].startswith("aumid:")
    assert order[1] == "create"
    assert order[2] == "start"
    assert "poll" not in order
    # shown 触发一次后才调度图标线程
    assert scheduled == []
    shown.fire()
    shown.fire()  # 第二次应被防重入忽略
    assert scheduled == [ico]
    assert order.count("schedule") == 1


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
