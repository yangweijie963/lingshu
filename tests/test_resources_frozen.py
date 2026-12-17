"""资源路径：可编辑安装与 PyInstaller 冻结包（mocked）解析。"""

from __future__ import annotations

from pathlib import Path

import pytest

import lingshu.resources as resources


@pytest.fixture()
def bundled_ui(tmp_path: Path) -> Path:
    ui = tmp_path / "desktop_ui"
    ui.mkdir()
    (ui / "index.html").write_text("<html></html>", encoding="utf-8")
    (ui / "app.js").write_text("//", encoding="utf-8")
    (ui / "app.css").write_text("/* */", encoding="utf-8")
    (ui / "lingshu.ico").write_bytes(b"\x00\x00\x01\x00" + b"\x00" * 8)
    return ui


def test_get_desktop_ui_dir_normal_install() -> None:
    assert not resources.is_frozen()
    ui = resources.get_desktop_ui_dir()
    assert ui.is_dir()
    assert (ui / "index.html").is_file()
    assert (ui / "app.js").is_file()
    assert (ui / "app.css").is_file()
    assert ui.name == "desktop_ui"


def test_get_desktop_icon_path_normal_install() -> None:
    icon = resources.get_desktop_icon_path()
    assert icon.is_file()
    assert icon.name == "lingshu.ico"
    assert icon.parent == resources.get_desktop_ui_dir()
    assert icon.read_bytes()[:4] == b"\x00\x00\x01\x00"


def test_frozen_meipass_desktop_ui(
    tmp_path: Path, bundled_ui: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # PyInstaller onedir 常见 datas 落点：_MEIPASS/desktop_ui
    monkeypatch.setattr(resources.sys, "frozen", True, raising=False)
    monkeypatch.setattr(resources.sys, "_MEIPASS", str(tmp_path), raising=False)

    assert resources.is_frozen()
    assert resources.get_meipass() == tmp_path
    assert resources.get_desktop_ui_dir() == bundled_ui
    icon = resources.get_desktop_icon_path()
    assert icon == bundled_ui / "lingshu.ico"
    assert icon.is_file()


def test_frozen_meipass_lingshu_package_layout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 备选 datas：_MEIPASS/lingshu/desktop_ui
    ui = tmp_path / "lingshu" / "desktop_ui"
    ui.mkdir(parents=True)
    (ui / "index.html").write_text("ok", encoding="utf-8")
    (ui / "lingshu.ico").write_bytes(b"\x00\x00\x01\x00" + b"\x00" * 4)

    monkeypatch.setattr(resources.sys, "frozen", True, raising=False)
    monkeypatch.setattr(resources.sys, "_MEIPASS", str(tmp_path), raising=False)

    assert resources.get_desktop_ui_dir() == ui
    assert resources.get_desktop_icon_path() == ui / "lingshu.ico"
    assert resources.get_package_dir() == tmp_path / "lingshu"


def test_frozen_without_dir_returns_convention_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(resources.sys, "frozen", True, raising=False)
    monkeypatch.setattr(resources.sys, "_MEIPASS", str(tmp_path), raising=False)
    # 目录尚未创建时仍返回约定路径，便于调用方报错
    assert resources.get_desktop_ui_dir() == tmp_path / "desktop_ui"
    assert resources.get_desktop_icon_path() == tmp_path / "desktop_ui" / "lingshu.ico"


def test_serve_uses_frozen_ui_root(
    tmp_path: Path, bundled_ui: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """serve._serve_desktop 通过 get_desktop_ui_dir 读冻结资源。"""
    import threading

    import httpx

    from lingshu.config import Settings
    from lingshu.hub import LingshuHub
    from lingshu.pairing import PairingStore
    from lingshu.serve import create_server

    monkeypatch.setattr(resources.sys, "frozen", True, raising=False)
    monkeypatch.setattr(resources.sys, "_MEIPASS", str(tmp_path), raising=False)

    settings = Settings(workdir=tmp_path / "work", model="mock", api_key="")
    (tmp_path / "work").mkdir()
    pairing = PairingStore(path=tmp_path / "companion.json")
    hub = LingshuHub(settings, mock=True, pairing=pairing)
    httpd = create_server(hub, host="127.0.0.1", port=0)
    port = httpd.server_address[1]
    httpd.listen_port = port
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.get(f"http://127.0.0.1:{port}/app/")
            assert resp.status_code == 200
            assert "<html>" in resp.text
    finally:
        httpd.shutdown()
        httpd.server_close()
