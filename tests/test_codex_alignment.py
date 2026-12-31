"""Codex 对齐：排队、会话元数据、侧边聊天、git 操作、审批模式。"""

from __future__ import annotations

import subprocess
import threading
import time
from pathlib import Path

import httpx
import pytest

from lingshu.config import Settings
from lingshu.hub import LingshuHub
from lingshu.pairing import PairingStore
from lingshu.serve import create_server
from lingshu.tools.base import ToolContext
from lingshu.tools.files import _write_file


@pytest.fixture()
def hub_server(tmp_path: Path):
    settings = Settings(workdir=tmp_path, model="deepseek-chat", api_key="test-key")
    pairing = PairingStore(path=tmp_path / "companion.json")
    hub = LingshuHub(settings, mock=True, pairing=pairing, threads_path=tmp_path / "threads.json")
    httpd = create_server(hub, host="127.0.0.1", port=0)
    port = httpd.server_address[1]
    httpd.listen_port = port
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    token = hub.desktop_bootstrap()["token"]
    base = f"http://127.0.0.1:{port}"
    try:
        yield hub, base, token
    finally:
        httpd.shutdown()
        httpd.server_close()


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def test_post_message_queues_while_running(hub_server) -> None:
    hub, base, token = hub_server
    with httpx.Client(timeout=10.0) as client:
        tid = client.post(f"{base}/v1/threads", headers=_headers(token), json={"title": "t"}).json()["id"]
        # Force running without finishing quickly: set status and enqueue via API
        state = hub._get(tid)
        assert state is not None
        with state.lock:
            state.status = "running"
        r = client.post(
            f"{base}/v1/threads/{tid}/messages",
            headers=_headers(token),
            json={"text": "后续指令"},
        )
        assert r.status_code == 202, r.text
        data = r.json()
        assert data["status"] == "running"
        assert len(data["queue"]) == 1
        assert data["queue"][0]["text"] == "后续指令"
        assert "请稍候" not in r.text


def test_thread_patch_pin_rename_archive(hub_server) -> None:
    hub, base, token = hub_server
    with httpx.Client(timeout=10.0) as client:
        tid = client.post(f"{base}/v1/threads", headers=_headers(token), json={}).json()["id"]
        r = client.patch(
            f"{base}/v1/threads/{tid}",
            headers=_headers(token),
            json={"title": "置顶会话", "pinned": True, "unread": True},
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["title"] == "置顶会话"
        assert body["pinned"] is True
        assert body["unread"] is True
        r2 = client.patch(
            f"{base}/v1/threads/{tid}",
            headers=_headers(token),
            json={"archived": True, "pinned": False},
        )
        assert r2.json()["archived"] is True


def test_sidechat_does_not_pollute_main_events(hub_server) -> None:
    _, base, token = hub_server
    with httpx.Client(timeout=15.0) as client:
        tid = client.post(f"{base}/v1/threads", headers=_headers(token), json={}).json()["id"]
        before = client.get(f"{base}/v1/threads/{tid}", headers=_headers(token)).json()
        main_count = len(before.get("events") or [])
        r = client.post(
            f"{base}/v1/threads/{tid}/sidechat/messages",
            headers=_headers(token),
            json={"text": "解释一下当前任务"},
        )
        assert r.status_code == 202, r.text
        # wait briefly for mock reply
        for _ in range(20):
            side = client.get(f"{base}/v1/threads/{tid}/sidechat", headers=_headers(token)).json()
            if any(m.get("role") == "assistant" for m in side.get("messages") or []):
                break
            time.sleep(0.05)
        after = client.get(f"{base}/v1/threads/{tid}", headers=_headers(token)).json()
        assert len(after.get("events") or []) == main_count


def test_git_stage_file_level(tmp_path: Path, hub_server) -> None:
    hub, base, token = hub_server
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=repo, check=True, capture_output=True)
    (repo / "a.txt").write_text("one\n", encoding="utf-8")
    subprocess.run(["git", "add", "a.txt"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)
    (repo / "a.txt").write_text("two\n", encoding="utf-8")
    hub.set_workdir(str(repo), from_desktop=True)
    with httpx.Client(timeout=10.0) as client:
        diff = client.get(f"{base}/v1/workspace/diff?scope=unstaged", headers=_headers(token)).json()
        assert diff.get("is_git") is True
        assert any(f.get("path") == "a.txt" for f in diff.get("files") or [])
        staged = client.post(
            f"{base}/v1/workspace/git",
            headers=_headers(token),
            json={"action": "stage", "paths": ["a.txt"]},
        )
        assert staged.status_code == 200, staged.text
        after = client.get(f"{base}/v1/workspace/diff?scope=staged", headers=_headers(token)).json()
        assert any(f.get("path") == "a.txt" for f in after.get("files") or [])


def test_approval_mode_settings(hub_server) -> None:
    _, base, token = hub_server
    with httpx.Client(timeout=10.0) as client:
        r = client.patch(
            f"{base}/v1/settings",
            headers=_headers(token),
            json={"approval_mode": "approve_for_me"},
        )
        assert r.status_code == 200, r.text
        assert r.json()["approval_mode"] == "approve_for_me"
        assert r.json()["auto_approve"] is False
        r2 = client.patch(
            f"{base}/v1/settings",
            headers=_headers(token),
            json={"approval_mode": "full"},
        )
        assert r2.json()["auto_approve"] is True


def test_ask_mode_confirms_file_writes(tmp_path: Path) -> None:
    called = {"n": 0}

    def confirm(_msg: str) -> bool:
        called["n"] += 1
        return False

    ctx = ToolContext(workdir=tmp_path, confirm=confirm, auto_approve=False, confirm_writes=True)
    out = _write_file(ctx, {"path": "x.txt", "content": "hi"})
    assert "拒绝" in out or '"ok": false' in out.lower() or "ok\": false" in out
    assert called["n"] == 1
    assert not (tmp_path / "x.txt").exists()


def test_approve_for_me_auto_allows_writes_but_confirms_risky_shell(tmp_path: Path) -> None:
    """帮我批准（approve_for_me）底层：confirm_writes=False 时写入不经 confirm；高风险 shell 仍询问。"""
    from lingshu.tools.shell import _run_shell

    called = {"n": 0}

    def confirm(_msg: str) -> bool:
        called["n"] += 1
        return False

    def runner(_cmd: str, _cwd: Path, _timeout: float) -> tuple[int, str, str]:
        return 0, "ran", ""

    # 与 hub approve_for_me 一致：confirm_writes=False, auto_approve=False
    ctx = ToolContext(
        workdir=tmp_path,
        confirm=confirm,
        confirm_shell=True,
        auto_approve=False,
        confirm_writes=False,
        runner=runner,
    )
    out = _write_file(ctx, {"path": "y.txt", "content": "ok"})
    assert (tmp_path / "y.txt").read_text(encoding="utf-8") == "ok"
    assert called["n"] == 0
    assert "false" not in out.lower() or '"ok": true' in out.lower() or '"ok":true' in out.replace(" ", "")

    shell_out = _run_shell(ctx, {"command": "rm -rf x"})
    assert called["n"] == 1
    assert "拒绝" in shell_out or '"ok": false' in shell_out.lower() or "ok\": false" in shell_out


def test_approval_mode_help_is_honest(hub_server) -> None:
    _, base, token = hub_server
    with httpx.Client(timeout=10.0) as client:
        r = client.patch(
            f"{base}/v1/settings",
            headers=_headers(token),
            json={"approval_mode": "approve_for_me"},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["approval_mode"] == "approve_for_me"
        assert body["auto_approve"] is False
        help_text = body.get("approval_mode_help") or ""
        assert "独立 AI" in help_text
        assert "不是模型" not in help_text


def test_desktop_ui_no_alert_and_keeps_menubar() -> None:
    root = Path(__file__).resolve().parents[1]
    html = (root / "src/lingshu/desktop_ui/index.html").read_text(encoding="utf-8")
    js = (root / "src/lingshu/desktop_ui/app.js").read_text(encoding="utf-8")
    assert "alert(" not in js
    assert "confirm(" not in js
    assert "window.prompt" not in js
    assert "menu-file" in html and "menu-edit" in html and "menu-view" in html
    assert "menu-window" in html and "menu-help" in html
    assert 'data-action="open-files">打开工作区文件' not in html
    assert 'data-action="refresh-workspace"' not in html
    assert 'data-action="copy-last-reply"' not in html
    assert 'data-action="search-threads"' not in html
    assert 'data-action="clear-input"' not in html
    assert 'data-action="interrupt"' not in html
    assert 'data-action="help-plugins"' not in html
    assert 'data-action="help-status"' not in html
    assert 'id="page-library"' not in html
    assert "侧边聊天为本地便签" not in html
    assert "btn-interrupt" not in html
    assert "btn-footer-connection" not in html
    assert "btn-theme-toggle" not in html
    assert "请求批准" in html and "帮我批准" in html and "完全访问" in html
    assert "帮我批准" in js
    assert "按规则放行" not in html
    assert 'data-value="approve_for_me"' in html and "帮我批准" in html
    # Phase 2A：正式恢复真实可用的「插件」入口（Skills / MCP / 已安装）
    assert 'id="btn-nav-plugins"' in html
    assert 'id="page-plugins"' in html
    assert 'data-plugins-tab="skills"' in html
    assert 'data-plugins-tab="mcp"' in html
    # Phase 2B
    assert 'id="btn-nav-automations"' in html
    assert 'id="page-browser"' in html
    assert 'id="btn-voice-mic"' in html
    assert "内置工具说明" not in js
    assert "敬请期待" not in html
    assert "假商店" not in html
    assert "btn-open-settings" in html
    assert "activity-panel" in html
    assert "command-palette" in html
    assert "function showToast" in js
    assert "请再运行一次灵枢电脑端以打开新窗口" not in js
    assert "bridge.new_window" in js
    assert "独立 AI" in html or "独立 AI" in js
    assert "hasPendingPayload()" in js
    assert "flushDraftSync" in js
    assert "thread-unread-dot" in js
    assert "diff-hunk-actions" in js or "暂存块" in js
    assert 'scope=${encodeURIComponent(scope)}' in js or "scope=" in js


def test_desktop_bridge_new_window(monkeypatch: pytest.MonkeyPatch) -> None:
    import types

    from lingshu.desktop import DesktopBridge

    created: list[dict] = []

    def _create(title, url, **kwargs):
        created.append({"title": title, "url": url, "kwargs": kwargs})
        return types.SimpleNamespace(title=title)

    fake = types.SimpleNamespace(create_window=_create)
    monkeypatch.setitem(__import__("sys").modules, "webview", fake)

    empty = DesktopBridge()
    assert empty.new_window()["ok"] is False

    bridge = DesktopBridge(ui_url="http://127.0.0.1:17820/app/")
    result = bridge.new_window()
    assert result["ok"] is True
    assert created and created[0]["url"] == "http://127.0.0.1:17820/app/"
    assert isinstance(created[0]["kwargs"].get("js_api"), DesktopBridge)
