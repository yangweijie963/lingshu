"""覆盖 Windows 实测打回项：中断、附件、草稿、diff 范围、主题、未读等。"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import httpx
import pytest

from lingshu.agent import Agent, AgentInterrupted
from lingshu.attachments import build_message_content, store_attachment
from lingshu.config import Settings
from lingshu.hub import LingshuHub
from lingshu.llm import ChatResult, ToolCall
from lingshu.pairing import PairingStore
from lingshu.projects import ProjectStore
from lingshu.serve import create_server
from lingshu.workspace_git import collect_scoped_diff, git_mutate


@pytest.fixture()
def hub_server(tmp_path: Path):
    settings = Settings(workdir=tmp_path, model="deepseek-chat", api_key="test-key")
    pairing = PairingStore(path=tmp_path / "companion.json")
    projects = ProjectStore(path=tmp_path / "projects.json")
    hub = LingshuHub(
        settings,
        mock=True,
        pairing=pairing,
        threads_path=tmp_path / "threads.json",
        projects=projects,
    )
    httpd = create_server(hub, host="127.0.0.1", port=0)
    port = httpd.server_address[1]
    httpd.listen_port = port
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    token = hub.desktop_bootstrap()["token"]
    base = f"http://127.0.0.1:{port}"
    try:
        yield hub, base, token, tmp_path
    finally:
        httpd.shutdown()
        httpd.server_close()


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


class _SlowStreamLLM:
    """逐字回调 on_text，便于测试流式中断。"""

    def __init__(self, text: str = "", delay: float = 0.02) -> None:
        self.text = text or "".join(f"{i}\n" for i in range(1, 80))
        self.delay = delay
        self.started = threading.Event()
        self.cancelled = False

    def chat(self, messages, tools=None, on_text=None, on_status=None):
        self.started.set()
        for ch in self.text:
            if on_text:
                on_text(ch)
            time.sleep(self.delay)
        return ChatResult(content=self.text, tool_calls=[])


def test_interrupt_stops_during_stream(tmp_path: Path) -> None:
    settings = Settings(workdir=tmp_path, model="m", api_key="k", confirm_shell=False)
    llm = _SlowStreamLLM()
    cancel = threading.Event()

    agent = Agent(settings, llm, auto_approve=True, should_cancel=cancel.is_set)
    err: list[BaseException] = []

    def run() -> None:
        try:
            agent.ask("数到很多")
        except BaseException as exc:  # noqa: BLE001
            err.append(exc)

    t = threading.Thread(target=run, daemon=True)
    t.start()
    assert llm.started.wait(2.0)
    time.sleep(0.08)
    cancel.set()
    t.join(timeout=3.0)
    assert not t.is_alive()
    assert err and isinstance(err[0], AgentInterrupted)


def test_attachment_text_inlined_for_model(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "attachments"
    root.mkdir()
    monkeypatch.setattr("lingshu.attachments.ATTACHMENTS_ROOT", root)
    meta = store_attachment(
        name="attach-note.txt",
        mime="text/plain",
        data_b64=__import__("base64").b64encode(b"ATTACH-595-CONTENT").decode("ascii"),
    )
    content, metas, _ = build_message_content(
        "请阅读附件",
        workdir=tmp_path,
        attachment_ids=[meta["id"]],
    )
    assert isinstance(content, str)
    assert "ATTACH-595-CONTENT" in content
    assert "用户上传的附件" in content
    assert "不要到工作区查找" in content
    assert metas and metas[0]["name"] == "attach-note.txt"


def test_draft_persisted_in_threads_json(hub_server) -> None:
    hub, base, token, tmp_path = hub_server
    with httpx.Client(timeout=10.0) as client:
        tid = client.post(f"{base}/v1/threads", headers=_headers(token), json={"title": "草稿"}).json()[
            "id"
        ]
        r = client.patch(
            f"{base}/v1/threads/{tid}",
            headers=_headers(token),
            json={"draft": {"text": "DRAFT-KEEP", "attachments": [], "workspace_paths": []}},
        )
        assert r.status_code == 200, r.text
        assert r.json().get("draft", {}).get("text") == "DRAFT-KEEP"
    raw = json.loads((tmp_path / "threads.json").read_text(encoding="utf-8"))
    item = next(t for t in raw["threads"] if t["id"] == tid)
    assert item.get("draft", {}).get("text") == "DRAFT-KEEP"

    # 重启 hub 后草稿仍在
    settings = Settings(workdir=tmp_path, model="deepseek-chat", api_key="test-key")
    hub2 = LingshuHub(
        settings,
        mock=True,
        pairing=PairingStore(path=tmp_path / "companion.json"),
        threads_path=tmp_path / "threads.json",
        projects=ProjectStore(path=tmp_path / "projects.json"),
    )
    detail = hub2.get_thread(tid)
    assert detail and detail.get("draft", {}).get("text") == "DRAFT-KEEP"


def test_theme_persisted_in_ui_prefs(hub_server) -> None:
    hub, base, token, tmp_path = hub_server
    with httpx.Client(timeout=10.0) as client:
        r = client.patch(
            f"{base}/v1/settings",
            headers=_headers(token),
            json={"theme": "dark"},
        )
        assert r.status_code == 200, r.text
        assert r.json()["theme"] == "dark"
    prefs = json.loads((tmp_path / "ui_prefs.json").read_text(encoding="utf-8"))
    assert prefs.get("theme") == "dark"

    hub2 = LingshuHub(
        Settings(workdir=tmp_path, model="m", api_key="k"),
        mock=True,
        pairing=PairingStore(path=tmp_path / "companion.json"),
        threads_path=tmp_path / "threads.json",
        projects=ProjectStore(path=tmp_path / "projects.json"),
    )
    assert hub2.status()["theme"] == "dark"


def test_workdir_restored_from_ui_prefs(tmp_path: Path) -> None:
    first = tmp_path / "proj-a"
    second = tmp_path / "proj-b"
    first.mkdir()
    second.mkdir()
    pairing = PairingStore(path=tmp_path / "companion.json")
    projects = ProjectStore(path=tmp_path / "projects.json")
    hub = LingshuHub(
        Settings(workdir=first, model="m", api_key="k"),
        mock=True,
        pairing=pairing,
        threads_path=tmp_path / "threads.json",
        projects=projects,
    )
    hub.set_workdir(str(second), from_desktop=True)
    assert hub.status()["workdir"] == str(second.resolve())

    hub2 = LingshuHub(
        Settings(workdir=first, model="m", api_key="k"),
        mock=True,
        pairing=pairing,
        threads_path=tmp_path / "threads.json",
        projects=projects,
    )
    assert Path(hub2.status()["workdir"]).resolve() == second.resolve()


def test_scoped_diff_unstaged_staged_branch(tmp_path: Path) -> None:
    import subprocess

    root = tmp_path / "repo"
    root.mkdir()
    subprocess.run(["git", "init"], cwd=root, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=root, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=root, check=True, capture_output=True)
    (root / "note.txt").write_text("v1\n", encoding="utf-8")
    subprocess.run(["git", "add", "note.txt"], cwd=root, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=root, check=True, capture_output=True)
    # ensure master/main exists name
    subprocess.run(["git", "branch", "-M", "master"], cwd=root, check=True, capture_output=True)

    (root / "note.txt").write_text("v2\n", encoding="utf-8")
    unstaged = collect_scoped_diff(root, "unstaged")
    assert any(f["path"] == "note.txt" for f in unstaged["files"])

    git_mutate(root, action="stage", paths=["note.txt"])
    staged = collect_scoped_diff(root, "staged")
    assert any(f["path"] == "note.txt" for f in staged["files"])
    unstaged2 = collect_scoped_diff(root, "unstaged")
    assert not any(f["path"] == "note.txt" for f in unstaged2["files"])

    branch = collect_scoped_diff(root, "branch")
    assert branch.get("base_branch") in {"master", "main"}
    assert any(f["path"] == "note.txt" for f in branch["files"])


def test_unread_flag_in_thread_summary(hub_server) -> None:
    _, base, token, _ = hub_server
    with httpx.Client(timeout=10.0) as client:
        tid = client.post(f"{base}/v1/threads", headers=_headers(token), json={"title": "未读"}).json()[
            "id"
        ]
        r = client.patch(
            f"{base}/v1/threads/{tid}",
            headers=_headers(token),
            json={"unread": True, "pinned": True},
        )
        assert r.status_code == 200
        assert r.json()["unread"] is True
        threads = client.get(f"{base}/v1/threads", headers=_headers(token)).json()["threads"]
        item = next(t for t in threads if t["id"] == tid)
        assert item["unread"] is True
        assert item["pinned"] is True


def test_ui_stop_button_queues_when_payload_present() -> None:
    root = Path(__file__).resolve().parents[1]
    js = (root / "src/lingshu/desktop_ui/app.js").read_text(encoding="utf-8")
    assert "加入队列" in js
    assert "busy && !hasPendingPayload()" in js
    assert "running && !hasPayload" in js or "running && !hasPendingPayload" in js


def test_installer_refreshes_desktop_shortcut() -> None:
    text = (Path(__file__).resolve().parents[1] / "packaging/windows/lingshu.iss").read_text(
        encoding="utf-8"
    )
    assert "CurStepChanged" in text
    assert "CreateShellLink" in text
    assert "autodesktop" in text
