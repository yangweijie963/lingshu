"""Composer 附件：UI 静态检查、上传 API、消息多模态与 DesktopBridge。"""

from __future__ import annotations

import base64
import re
import threading
import types
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import httpx
import pytest

from lingshu.agent import Agent
from lingshu.attachments import ATTACHMENTS_ROOT, store_attachment
from lingshu.config import Settings
from lingshu.desktop import DesktopBridge
from lingshu.hub import LingshuHub
from lingshu.llm import ChatResult, LLMError, ToolCall
from lingshu.pairing import PairingStore
from lingshu.serve import create_server

ROOT = Path(__file__).resolve().parents[1]
APP_JS = ROOT / "src" / "lingshu" / "desktop_ui" / "app.js"
APP_HTML = ROOT / "src" / "lingshu" / "desktop_ui" / "index.html"
APP_CSS = ROOT / "src" / "lingshu" / "desktop_ui" / "app.css"


@pytest.fixture()
def attach_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "attachments"
    root.mkdir()
    monkeypatch.setattr("lingshu.attachments.ATTACHMENTS_ROOT", root)
    return root


@pytest.fixture()
def hub_server(tmp_path: Path, attach_root: Path):
    settings = Settings(workdir=tmp_path, model="mock-model", api_key="")
    pairing = PairingStore(path=tmp_path / "companion.json")
    hub = LingshuHub(settings, mock=True, pairing=pairing, threads_path=tmp_path / "threads.json")
    httpd = create_server(hub, host="127.0.0.1", port=0)
    port = httpd.server_address[1]
    httpd.listen_port = port
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    try:
        yield hub, base, port, tmp_path
    finally:
        httpd.shutdown()
        httpd.server_close()


def _token(hub: LingshuHub) -> str:
    return hub.pairing.ensure_desktop_token()


def _headers(token: str) -> dict[str, str]:
    return {"X-Lingshu-Token": token}


# ---------- UI static ----------


def test_ui_has_popover_and_no_prompt_on_plus() -> None:
    js = APP_JS.read_text(encoding="utf-8")
    html = APP_HTML.read_text(encoding="utf-8")
    css = APP_CSS.read_text(encoding="utf-8")

    assert 'id="composer-attachments"' in html
    assert 'id="composer-plus-menu"' in html
    # Codex 风格：+ 菜单仅「文件和文件夹」；工作区引用走 @
    plus_menu = html[html.index('id="composer-plus-menu"') : html.index('id="composer-plus-picker"')]
    assert "文件和文件夹" in plus_menu
    assert 'data-plus-action="attach-files-folders"' in plus_menu
    assert "新建会话" not in plus_menu
    assert "引用工作区文件" not in plus_menu
    assert "文件和图片" not in plus_menu
    assert "添加项目文件夹" not in plus_menu
    assert 'data-plus-action="new-session"' not in plus_menu
    assert 'data-plus-action="attach-workspace"' not in plus_menu
    assert 'data-plus-action="add-folder"' not in plus_menu
    assert 'data-plus-action="attach-files"' not in plus_menu
    assert 'id="btn-new-thread"' in html
    assert "新聊天" in html
    assert "composer-plus-menu" in css
    assert "composer-attachments" in css

    # 桌面 WebView 不得使用原生 prompt / confirm（含自定义模型）
    assert "window.prompt" not in js
    assert "window.confirm" not in js
    assert "promptCustomModel" in js
    assert 'id="model-custom-dialog"' in html
    # Enter 应确认：#model-custom-form 唯一 type=submit 为确定 (value=ok)
    form = html[
        html.index('id="model-custom-form"') : html.index(
            "</dialog>", html.index('id="model-custom-form"')
        )
    ]
    submit_btns = re.findall(r"<button\b[^>]*\btype=\"submit\"[^>]*>", form)
    assert len(submit_btns) == 1
    assert 'value="ok"' in submit_btns[0]
    assert re.search(
        r'<button\b[^>]*\btype="button"[^>]*\bid="btn-model-custom-cancel"|'
        r'<button\b[^>]*\bid="btn-model-custom-cancel"[^>]*\btype="button"',
        form,
    )
    assert "openComposerPlusMenu" in js
    assert "closeComposerPlusMenu" in js
    assert "pickFilesAndFolders" in js
    assert "syncAtMentionFromInput" in js
    assert "showWorkspacePicker" in js
    assert "clearChatView()" in js
    assert "pick_files" in js
    assert "pick_folder" in js
    assert "/v1/attachments" in js
    assert "workspace_paths" in js
    assert "drag-over" in js
    assert 'addEventListener("paste"' in js


def test_startup_focus_still_preserved() -> None:
    js = APP_JS.read_text(encoding="utf-8")
    assert "function showLauncher({ focusSearch = false } = {})" in js
    boot = js[js.index("async function bootstrap()") : js.index("async function refreshStatus()")]
    assert "showLauncher({ focusSearch: false })" in boot
    assert "el.chatInput.focus()" in boot


def test_ui_codex_dedupe_and_cancel_does_not_chain_folder() -> None:
    js = APP_JS.read_text(encoding="utf-8")
    html = APP_HTML.read_text(encoding="utf-8")

    # 取消文件对话框不得追加文件夹对话框
    pick_fn = js[
        js.index("async function pickFilesAndFolders()") : js.index("async function runPlusAction")
    ]
    assert "pick_folder" not in pick_fn

    # 侧栏：保留新聊天 / 项目+ / 设置；手机遥控与主题收口到设置；去掉资料库等
    assert 'id="btn-new-thread"' in html
    assert 'id="btn-add-project"' in html
    assert 'id="btn-open-settings"' in html
    assert 'id="btn-footer-connection"' not in html
    assert 'id="btn-theme-toggle"' not in html
    assert 'id="brand-mark"' in html
    assert 'id="btn-nav-library"' not in html
    assert 'id="btn-nav-review"' not in html
    assert 'id="btn-nav-more"' not in html
    assert 'id="more-menu"' not in html
    assert 'id="btn-brand"' not in html
    assert 'id="brand-menu"' not in html
    assert 'id="btn-connection"' not in html
    assert 'id="btn-show-workdir"' not in html
    assert 'id="btn-menu-theme"' not in html
    assert 'id="btn-menu-refresh"' not in html

    # 菜单：保留 Codex 风格项；删除已确认不该出现的重复/假项
    assert 'data-action="switch-workdir"' not in html
    assert 'data-action="phone-pair"' not in html
    assert 'data-action="toggle-theme"' not in html
    assert 'data-action="refresh-workspace"' not in html
    assert 'data-action="open-review"' in html
    assert 'data-action="help-plugins"' not in html
    assert 'data-action="open-settings"' in html
    assert 'data-action="help-shortcuts"' in html
    assert 'data-menu="window"' in html

    # 项目 + 走原生文件夹对话框
    assert "addProjectFolderFromSidebar" in js
    assert "pick_folder" in js[js.index("async function addProjectFolderFromSidebar()") :]

    # 帮助菜单已移除「已启用工具与插件 / 工作区与连接信息」
    assert 'case "help-plugins"' not in js
    assert 'case "help-status"' not in js

    # Phase 2A 恢复真实插件入口（非说明占位页）
    assert 'id="btn-nav-plugins"' in html
    assert 'id="page-plugins"' in html
    assert "内置工具说明" not in js
    assert 'openTab("plugins"' in js
    assert "敬请期待" not in html


# ---------- attachments API ----------


def test_post_get_attachment_image_text_binary(hub_server, attach_root: Path) -> None:
    hub, base, _port, _work = hub_server
    token = _token(hub)
    h = _headers(token)

    png = base64.b64encode(
        b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    ).decode("ascii")
    txt = base64.b64encode("你好灵枢\n".encode("utf-8")).decode("ascii")
    bin_data = base64.b64encode(b"%PDF-1.4 binary\x00\x01\x02").decode("ascii")

    with httpx.Client(timeout=5.0) as client:
        img = client.post(
            f"{base}/v1/attachments",
            headers=h,
            json={"name": "shot.png", "mime": "image/png", "data_b64": png},
        )
        assert img.status_code == 201
        assert img.json()["kind"] == "image"
        assert img.json()["name"] == "shot.png"

        text = client.post(
            f"{base}/v1/attachments",
            headers=h,
            json={"name": "note.txt", "mime": "text/plain", "data_b64": txt},
        )
        assert text.status_code == 201
        assert text.json()["kind"] == "text"

        binary = client.post(
            f"{base}/v1/attachments",
            headers=h,
            json={"name": "doc.pdf", "mime": "application/pdf", "data_b64": bin_data},
        )
        assert binary.status_code == 201
        assert binary.json()["kind"] == "binary"

        got = client.get(f"{base}/v1/attachments/{img.json()['id']}", headers=h)
        assert got.status_code == 200
        assert got.headers["content-type"].startswith("image/")
        assert got.content.startswith(b"\x89PNG")


def test_attachment_auth_required_and_rejects(hub_server, attach_root: Path) -> None:
    hub, base, _port, _work = hub_server
    token = _token(hub)
    tiny = base64.b64encode(b"hi").decode("ascii")

    with httpx.Client(timeout=5.0) as client:
        noauth = client.post(
            f"{base}/v1/attachments",
            json={"name": "a.txt", "mime": "text/plain", "data_b64": tiny},
        )
        assert noauth.status_code == 401

        # >10MB decoded
        huge = base64.b64encode(b"x" * (10 * 1024 * 1024 + 1)).decode("ascii")
        big = client.post(
            f"{base}/v1/attachments",
            headers=_headers(token),
            json={"name": "big.bin", "mime": "application/octet-stream", "data_b64": huge},
        )
        assert big.status_code == 400
        assert "过大" in big.json()["error"]

        bad_id = client.get(f"{base}/v1/attachments/not-a-valid-id", headers=_headers(token))
        assert bad_id.status_code == 400

        missing = client.get(
            f"{base}/v1/attachments/{'a' * 32}",
            headers=_headers(token),
        )
        assert missing.status_code == 404


def test_attachment_filename_path_traversal_stripped(hub_server, attach_root: Path) -> None:
    hub, base, _port, _work = hub_server
    token = _token(hub)
    data = base64.b64encode(b"safe").decode("ascii")
    with httpx.Client(timeout=5.0) as client:
        res = client.post(
            f"{base}/v1/attachments",
            headers=_headers(token),
            json={"name": "../etc/passwd", "mime": "text/plain", "data_b64": data},
        )
        assert res.status_code == 201
        assert res.json()["name"] == "passwd"
        assert ".." not in res.json()["name"]
        # 确写在 attachments root 下
        folder = attach_root / res.json()["id"]
        assert folder.is_dir()
        assert (folder / "blob").is_file()


# ---------- messages + multimodal ----------


class _CaptureLLM:
    def __init__(self) -> None:
        self.calls: list[list[dict[str, Any]]] = []
        self.fail_vision_once = False

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        on_text=None,
        on_status=None,
    ) -> ChatResult:
        import copy

        # 深拷贝：Agent 会继续往同一 messages 列表追加 assistant
        self.calls.append(copy.deepcopy(messages))
        last = messages[-1] if messages else {}
        content = last.get("content")
        if self.fail_vision_once and isinstance(content, list):
            self.fail_vision_once = False
            raise LLMError("HTTP 400: model does not support image inputs / vision")
        text = "收到附件。"
        if on_text:
            on_text(text)
        return ChatResult(content=text, tool_calls=[])


def _wait_idle(hub: LingshuHub, tid: str, *, timeout: float = 5.0) -> None:
    import time

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        state = hub._get(tid)
        assert state is not None
        if state.status in {"idle", "error"}:
            return
        time.sleep(0.05)
    raise AssertionError("thread did not become idle")


def _install_capture_agent(hub: LingshuHub, tid: str, capture: _CaptureLLM) -> Any:
    state = hub._get(tid)
    assert state is not None

    def on_event(kind: str, payload: dict[str, Any]) -> None:
        hub._push(state, kind, payload)

    state.agent = Agent(
        hub.settings,
        capture,
        auto_approve=True,
        on_event=on_event,
        should_cancel=lambda: state.cancel.is_set(),
    )
    return state


def test_post_message_text_only_backward_compat(hub_server) -> None:
    hub, base, _port, _work = hub_server
    token = _token(hub)
    with httpx.Client(timeout=5.0) as client:
        th = client.post(
            f"{base}/v1/threads",
            headers=_headers(token),
            json={"title": "新会话"},
        )
        assert th.status_code == 201
        tid = th.json()["id"]
        capture = _CaptureLLM()
        _install_capture_agent(hub, tid, capture)

        msg = client.post(
            f"{base}/v1/threads/{tid}/messages",
            headers=_headers(token),
            json={"text": "只发文字"},
        )
        assert msg.status_code == 202
        _wait_idle(hub, tid)
        assert capture.calls
        last = capture.calls[0][-1]
        assert last["role"] == "user"
        assert last["content"] == "只发文字"


def test_attachment_only_message_and_text_injection(hub_server, attach_root: Path) -> None:
    hub, base, _port, work = hub_server
    token = _token(hub)
    (work / "src").mkdir()
    (work / "src" / "main.py").write_text("print('ws')\n", encoding="utf-8")

    txt_b64 = base64.b64encode("# uploaded note\n".encode("utf-8")).decode("ascii")
    with httpx.Client(timeout=5.0) as client:
        h = _headers(token)
        up = client.post(
            f"{base}/v1/attachments",
            headers=h,
            json={"name": "note.md", "mime": "text/markdown", "data_b64": txt_b64},
        )
        assert up.status_code == 201
        aid = up.json()["id"]

        th = client.post(f"{base}/v1/threads", headers=h, json={"title": "新会话"})
        tid = th.json()["id"]
        capture = _CaptureLLM()
        state = _install_capture_agent(hub, tid, capture)

        # 仅附件、无 text
        msg = client.post(
            f"{base}/v1/threads/{tid}/messages",
            headers=h,
            json={"text": "", "attachments": [{"id": aid}], "workspace_paths": ["src/main.py"]},
        )
        assert msg.status_code == 202
        _wait_idle(hub, tid)

        user_content = capture.calls[0][-1]["content"]
        assert isinstance(user_content, str)
        assert "uploaded note" in user_content
        assert "print('ws')" in user_content

        # 事件应保存附件元数据，text 为空字符串
        events = [e for e in state.events if e.kind == "user"]
        assert events
        payload = events[0].payload
        assert payload.get("text") == ""
        assert payload.get("attachments")
        assert payload["attachments"][0]["id"] == aid
        assert "src/main.py" in (payload.get("workspace_paths") or [])


def test_workspace_path_traversal_returns_400(hub_server) -> None:
    hub, base, _port, _work = hub_server
    token = _token(hub)
    with httpx.Client(timeout=5.0) as client:
        h = _headers(token)
        th = client.post(f"{base}/v1/threads", headers=h, json={"title": "t"})
        tid = th.json()["id"]
        bad = client.post(
            f"{base}/v1/threads/{tid}/messages",
            headers=h,
            json={"text": "x", "workspace_paths": ["../etc/passwd"]},
        )
        assert bad.status_code == 400
        assert "越出" in bad.json()["error"] or "路径" in bad.json()["error"]


def test_image_multimodal_and_vision_fallback(hub_server, attach_root: Path) -> None:
    hub, base, _port, _work = hub_server
    token = _token(hub)
    png = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\x00" * 16).decode("ascii")

    with httpx.Client(timeout=5.0) as client:
        h = _headers(token)
        up = client.post(
            f"{base}/v1/attachments",
            headers=h,
            json={"name": "a.png", "mime": "image/png", "data_b64": png},
        )
        aid = up.json()["id"]
        th = client.post(f"{base}/v1/threads", headers=h, json={"title": "t"})
        tid = th.json()["id"]
        capture = _CaptureLLM()
        capture.fail_vision_once = True
        _install_capture_agent(hub, tid, capture)

        msg = client.post(
            f"{base}/v1/threads/{tid}/messages",
            headers=h,
            json={"text": "看图", "attachments": [aid]},
        )
        assert msg.status_code == 202
        _wait_idle(hub, tid)

        assert len(capture.calls) >= 2
        first_user = capture.calls[0][-1]["content"]
        assert isinstance(first_user, list)
        assert any(p.get("type") == "image_url" for p in first_user if isinstance(p, dict))

        second_user = capture.calls[1][-1]["content"]
        assert isinstance(second_user, str)
        assert "不支持" in second_user or "图片" in second_user


def test_restart_rebuild_preserves_attachment_context(
    hub_server, attach_root: Path, tmp_path: Path
) -> None:
    hub, base, _port, work = hub_server
    token = _token(hub)
    (work / "readme.md").write_text("workspace body\n", encoding="utf-8")
    txt = base64.b64encode(b"upload body\n").decode("ascii")

    with httpx.Client(timeout=5.0) as client:
        h = _headers(token)
        up = client.post(
            f"{base}/v1/attachments",
            headers=h,
            json={"name": "u.txt", "mime": "text/plain", "data_b64": txt},
        )
        aid = up.json()["id"]
        th = client.post(f"{base}/v1/threads", headers=h, json={"title": "t"})
        tid = th.json()["id"]
        capture = _CaptureLLM()
        state = _install_capture_agent(hub, tid, capture)
        client.post(
            f"{base}/v1/threads/{tid}/messages",
            headers=h,
            json={
                "text": "hello",
                "attachments": [{"id": aid}],
                "workspace_paths": ["readme.md"],
            },
        )
        _wait_idle(hub, tid)

    # 模拟重启：丢掉 agent，从事件重建
    assert any(e.kind == "user" for e in state.events)
    state.agent = None
    state.saved_messages = None
    rebuilt_agent = hub._agent_for(state)
    user_msgs = [m for m in rebuilt_agent.messages if m.get("role") == "user"]
    assert user_msgs
    content = user_msgs[0]["content"]
    assert isinstance(content, str)
    assert "upload body" in content
    assert "workspace body" in content
    assert "hello" in content


# ---------- DesktopBridge ----------


def test_desktop_bridge_pick_files_and_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    small = tmp_path / "ok.txt"
    small.write_text("hello", encoding="utf-8")
    big = tmp_path / "big.bin"
    big.write_bytes(b"z" * (10 * 1024 * 1024 + 8))
    folder = tmp_path / "proj"
    folder.mkdir()

    class FakeDialog:
        OPEN = 10
        FOLDER = 20

    fake_webview = types.SimpleNamespace(
        FileDialog=FakeDialog,
        OPEN_DIALOG=10,
        FOLDER_DIALOG=20,
    )
    monkeypatch.setitem(__import__("sys").modules, "webview", fake_webview)

    bridge = DesktopBridge()
    window = MagicMock()
    bridge.bind_window(window)

    window.create_file_dialog.return_value = [str(small), str(big), str(folder)]
    result = bridge.pick_files()
    assert len(result["files"]) == 1
    assert result["files"][0]["name"] == "ok.txt"
    assert base64.b64decode(result["files"][0]["data_b64"]) == b"hello"
    assert any(s["name"] == "big.bin" for s in result["skipped"])
    assert result["folders"] == [str(folder.resolve())]

    window.create_file_dialog.return_value = [str(folder)]
    picked = bridge.pick_folder()
    assert picked == str(folder)

    # 无任意路径读取 API
    assert not hasattr(bridge, "read_file")
    assert not hasattr(bridge, "read_path")


def test_open_desktop_window_registers_js_api(monkeypatch: pytest.MonkeyPatch) -> None:
    from lingshu.desktop import open_desktop_window

    captured: dict[str, Any] = {}

    class _Shown:
        def __iadd__(self, fn):  # noqa: ANN001
            return self

    def _create(*_a, **kwargs):
        captured["kwargs"] = kwargs
        return types.SimpleNamespace(events=types.SimpleNamespace(shown=_Shown()))

    fake = types.SimpleNamespace(create_window=_create, start=lambda *a, **k: None, FileDialog=types.SimpleNamespace(OPEN=1, FOLDER=2))
    monkeypatch.setitem(__import__("sys").modules, "webview", fake)
    open_desktop_window("http://127.0.0.1:9/app/")
    assert "js_api" in captured["kwargs"]
    bridge = captured["kwargs"]["js_api"]
    assert isinstance(bridge, DesktopBridge)
    assert bridge._ui_url == "http://127.0.0.1:9/app/"
    assert hasattr(bridge, "new_window")


def test_version_bumped_to_0_5_4() -> None:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    from lingshu import __version__

    assert 'version = "0.5.4"' in text
    assert __version__ == "0.5.4"
