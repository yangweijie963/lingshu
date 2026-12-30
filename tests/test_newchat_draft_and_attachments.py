"""回归：新聊天草稿隔离（清单 19）与发送时附件不被 ensureThread 清掉（清单 15）。"""

from __future__ import annotations

import base64
import json
import re
import threading
import time
from pathlib import Path
from typing import Any

import httpx
import pytest

from lingshu.attachments import store_attachment
from lingshu.config import Settings
from lingshu.hub import LingshuHub
from lingshu.llm import ChatResult
from lingshu.pairing import PairingStore
from lingshu.serve import create_server

ROOT = Path(__file__).resolve().parents[1]
APP_JS = ROOT / "src" / "lingshu" / "desktop_ui" / "app.js"


@pytest.fixture()
def attach_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "attachments"
    root.mkdir()
    monkeypatch.setattr("lingshu.attachments.ATTACHMENTS_ROOT", root)
    return root


@pytest.fixture()
def hub_server(tmp_path: Path, attach_root: Path):
    settings = Settings(workdir=tmp_path / "work", model="m", api_key="k")
    settings.workdir.mkdir(parents=True, exist_ok=True)
    pairing = PairingStore(path=tmp_path / "companion.json")
    hub = LingshuHub(
        settings,
        mock=True,
        pairing=pairing,
        threads_path=tmp_path / "threads.json",
    )
    httpd = create_server(hub, host="127.0.0.1", port=0)
    port = httpd.server_address[1]
    httpd.listen_port = port
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    try:
        yield hub, base, tmp_path / "threads.json"
    finally:
        httpd.shutdown()
        httpd.server_close()


def _token(hub: LingshuHub) -> str:
    return hub.pairing.ensure_desktop_token()


def _headers(token: str) -> dict[str, str]:
    return {"X-Lingshu-Token": token, "Content-Type": "application/json"}


def _fn_source(js: str, name: str) -> str:
    """Extract a top-level function body by name (best-effort brace match)."""
    m = re.search(rf"(?:async\s+)?function\s+{re.escape(name)}\s*\(", js)
    assert m, f"function {name} not found"
    start = m.start()
    # Skip the parameter list (may contain `{ restoreComposer = true }`) before the body.
    i = m.end() - 1
    depth_paren = 0
    body_start = None
    for j in range(m.end() - 1, len(js)):
        ch = js[j]
        if ch == "(":
            depth_paren += 1
        elif ch == ")":
            depth_paren -= 1
            if depth_paren == 0:
                body_start = js.index("{", j + 1)
                break
    assert body_start is not None, f"body not found for {name}"
    depth = 0
    for j in range(body_start, len(js)):
        ch = js[j]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return js[start : j + 1]
    raise AssertionError(f"unbalanced braces for {name}")


def test_clear_chat_view_clears_composer_draft_text() -> None:
    """复现 19j：切到新聊天时必须清空输入框，不能残留上一会话草稿。"""
    js = APP_JS.read_text(encoding="utf-8")
    clear_view = _fn_source(js, "clearChatView")
    assert "clearComposerInput()" in clear_view or 'el.chatInput.value = ""' in clear_view
    assert "clearPendingAttachments()" in clear_view or "clearComposerInput()" in clear_view

    # 所有进入新聊天的入口：先 persist，再 clear（草稿不丢、输入框清空）
    assert "persistCurrentDraft();\n        clearChatView();" in js or (
        "persistCurrentDraft();" in js and "clearChatView();" in js
    )
    btn_new = js[js.index('el.btnNew.addEventListener("click"') : js.index('el.btnNew.addEventListener("click"') + 350]
    assert "persistCurrentDraft()" in btn_new
    assert "clearChatView()" in btn_new
    menu = _fn_source(js, "runMenuAction")
    assert 'case "new-chat"' in menu
    assert "persistCurrentDraft()" in menu
    assert "clearChatView()" in menu

    composer = _fn_source(js, "clearComposerInput")
    assert 'el.chatInput.value = ""' in composer

    # 切到新聊天时必须清掉排队条，避免残留「已排队」提示
    assert "state.queueItems = []" in clear_view or "state.queueItems=[]" in clear_view.replace(" ", "")
    assert "renderQueueBar()" in clear_view


def test_send_message_snapshots_attachments_before_ensure_thread() -> None:
    """复现 15c→15d：ensureThread→selectThread→restoreDraft(空) 曾清掉附件。"""
    js = APP_JS.read_text(encoding="utf-8")
    send = _fn_source(js, "sendMessage")
    ensure = _fn_source(js, "ensureThread")
    select = _fn_source(js, "selectThread")

    # 快照必须出现在 ensureThread 调用之前
    snap_idx = send.index("pendingAttachments")
    ensure_idx = send.index("ensureThread(")
    assert snap_idx < ensure_idx, "attachments must be snapshotted before ensureThread"

    assert "restoreComposer: false" in send or "restoreComposer:false" in send.replace(" ", "")
    assert "restoreComposer" in ensure or "restoreComposer" in select
    assert "if (restoreComposer)" in select
    assert "restoreDraft(" in select

    # POST body 仍带 attachments
    assert "body.attachments = attachments" in send


class _CaptureLLM:
    def __init__(self) -> None:
        self.calls: list[list[dict[str, Any]]] = []

    def chat(self, messages, tools=None, on_text=None, on_status=None):
        import copy

        self.calls.append(copy.deepcopy(messages))
        text = "ATTACHMENT_BODY_OK"
        last = messages[-1] if messages else {}
        content = last.get("content")
        blob = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
        if "NOTE-F22469FA" in blob:
            text = "NOTE-F22469FA"
        if on_text:
            on_text(text)
        return ChatResult(content=text, tool_calls=[])


def _wait_idle(hub: LingshuHub, tid: str, *, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        state = hub._get(tid)
        assert state is not None
        with state.lock:
            if state.status in {"idle", "error"}:
                return
        time.sleep(0.05)
    raise AssertionError("thread did not become idle")


def _install_capture_agent(hub: LingshuHub, tid: str, capture: _CaptureLLM):
    from lingshu.agent import Agent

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


def test_new_thread_first_message_persists_attachments_and_embeds(
    hub_server, attach_root: Path
) -> None:
    """模拟「新聊天」首条带附件消息：创建线程后立刻 POST，attachments 必须进事件并交给模型。"""
    hub, base, threads_path = hub_server
    token = _token(hub)
    h = _headers(token)
    note = "NOTE-F22469FA\nline2\n"
    meta = store_attachment(
        name="attach-note-f22469fa.txt",
        mime="text/plain",
        data_b64=base64.b64encode(note.encode("utf-8")).decode("ascii"),
    )

    with httpx.Client(timeout=10.0) as client:
        created = client.post(f"{base}/v1/threads", headers=h, json={"title": "新会话"})
        assert created.status_code == 201
        tid = created.json()["id"]
        capture = _CaptureLLM()
        state = _install_capture_agent(hub, tid, capture)

        posted = client.post(
            f"{base}/v1/threads/{tid}/messages",
            headers=h,
            json={
                "text": "请读取我附加的 attach-note-f22469fa.txt，只原样回复文件里的全部内容",
                "attachments": [{"id": meta["id"]}],
            },
        )
        assert posted.status_code == 202
        _wait_idle(hub, tid)

        user_events = [e for e in state.events if e.kind == "user"]
        assert user_events
        payload = user_events[0].payload or {}
        assert payload.get("attachments"), payload
        assert payload["attachments"][0]["id"] == meta["id"]

        detail = client.get(f"{base}/v1/threads/{tid}", headers=h).json()
        api_users = [e for e in detail.get("events") or [] if e.get("kind") == "user"]
        assert api_users
        assert (api_users[0].get("payload") or {}).get("attachments")

    raw = json.loads(threads_path.read_text(encoding="utf-8"))
    item = next(t for t in raw.get("threads") or [] if t.get("id") == tid)
    user = next(e for e in (item.get("events") or []) if e.get("kind") == "user")
    assert (user.get("payload") or {}).get("attachments")

    assert capture.calls, "model was never called"
    last_user = capture.calls[0][-1]
    content = last_user.get("content")
    blob = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
    assert "NOTE-F22469FA" in blob


def test_existing_thread_message_with_attachments_still_works(
    hub_server, attach_root: Path
) -> None:
    hub, base, _threads_path = hub_server
    token = _token(hub)
    h = _headers(token)
    meta = store_attachment(
        name="attach-note-f22469fa.txt",
        mime="text/plain",
        data_b64=base64.b64encode(b"NOTE-F22469FA").decode("ascii"),
    )

    with httpx.Client(timeout=10.0) as client:
        tid = client.post(f"{base}/v1/threads", headers=h, json={"title": "已有会话"}).json()["id"]
        capture = _CaptureLLM()
        state = _install_capture_agent(hub, tid, capture)
        client.post(f"{base}/v1/threads/{tid}/messages", headers=h, json={"text": "hello"})
        _wait_idle(hub, tid)
        client.post(
            f"{base}/v1/threads/{tid}/messages",
            headers=h,
            json={"text": "读附件", "attachments": [meta["id"]]},
        )
        _wait_idle(hub, tid)
        users = [e for e in state.events if e.kind == "user"]
        assert any((e.payload or {}).get("attachments") for e in users)

    assert any("NOTE-F22469FA" in json.dumps(c, ensure_ascii=False) for c in capture.calls)


def test_draft_isolation_persists_previous_thread(hub_server) -> None:
    """切到新聊天前 persist 的草稿，在原会话上仍能读回。"""
    hub, base, threads_path = hub_server
    token = _token(hub)
    h = _headers(token)
    with httpx.Client(timeout=10.0) as client:
        tid = client.post(f"{base}/v1/threads", headers=h, json={"title": "重命名-F22469FA"}).json()[
            "id"
        ]
        r = client.patch(
            f"{base}/v1/threads/{tid}",
            headers=h,
            json={
                "draft": {
                    "text": "DRAFT-PERSIST-F22469FA",
                    "attachments": [],
                    "workspace_paths": [],
                }
            },
        )
        assert r.status_code == 200
        assert r.json().get("draft", {}).get("text") == "DRAFT-PERSIST-F22469FA"

        # 「新聊天」不会写 null 到旧会话；旧草稿仍在
        detail = client.get(f"{base}/v1/threads/{tid}", headers=h).json()
        assert detail.get("draft", {}).get("text") == "DRAFT-PERSIST-F22469FA"

    data = json.loads(threads_path.read_text(encoding="utf-8"))
    item = next(t for t in data["threads"] if t["id"] == tid)
    assert item.get("draft", {}).get("text") == "DRAFT-PERSIST-F22469FA"
