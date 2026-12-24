"""全局会话状态 SSE：GET /v1/threads/stream 在状态跃迁时实时推送。"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import httpx
import pytest

from lingshu.config import Settings
from lingshu.hub import LingshuHub, PendingApproval
from lingshu.pairing import PairingStore
from lingshu.serve import create_server


@pytest.fixture()
def hub_server(tmp_path: Path):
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
        yield hub, base
    finally:
        httpd.shutdown()
        httpd.server_close()


def _token(hub: LingshuHub) -> str:
    return hub.pairing.ensure_desktop_token()


def _headers(token: str) -> dict[str, str]:
    return {"X-Lingshu-Token": token, "Content-Type": "application/json"}


def _parse_sse_frames(raw: str) -> list[tuple[str | None, dict | None, str | None]]:
    """返回 (event, data_dict, comment) 列表。"""
    frames: list[tuple[str | None, dict | None, str | None]] = []
    for block in raw.split("\n\n"):
        block = block.strip("\n")
        if not block:
            continue
        event = None
        data_lines: list[str] = []
        comment = None
        for line in block.split("\n"):
            if line.startswith(":"):
                comment = line[1:].lstrip()
            elif line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:"):
                data_lines.append(line[5:].lstrip())
        if comment is not None and not data_lines:
            frames.append((None, None, comment))
            continue
        data = None
        if data_lines:
            data = json.loads("\n".join(data_lines))
        frames.append((event, data, comment))
    return frames


def test_threads_stream_requires_auth(hub_server) -> None:
    _hub, base = hub_server
    with httpx.Client(timeout=5.0) as client:
        res = client.get(f"{base}/v1/threads/stream")
        assert res.status_code == 401


def test_threads_stream_snapshot_then_waiting_approval(hub_server) -> None:
    hub, base = hub_server
    token = _token(hub)
    h = _headers(token)

    with httpx.Client(timeout=5.0) as client:
        tid = client.post(f"{base}/v1/threads", headers=h, json={"title": "SSE-审批"}).json()["id"]

    received: list[dict] = []
    error: list[BaseException] = []
    ready = threading.Event()

    def reader() -> None:
        try:
            with httpx.Client(timeout=None) as client:
                with client.stream(
                    "GET",
                    f"{base}/v1/threads/stream",
                    headers={"X-Lingshu-Token": token},
                ) as resp:
                    assert resp.status_code == 200
                    assert "text/event-stream" in resp.headers.get("content-type", "")
                    buf = ""
                    for chunk in resp.iter_text():
                        buf += chunk
                        while "\n\n" in buf:
                            block, buf = buf.split("\n\n", 1)
                            frames = _parse_sse_frames(block + "\n\n")
                            for event, data, _comment in frames:
                                if event == "snapshot":
                                    ready.set()
                                if event == "thread_status" and isinstance(data, dict):
                                    received.append(data)
                                    if data.get("status") == "waiting_approval":
                                        return
                        if len(received) > 20:
                            return
        except BaseException as exc:  # noqa: BLE001 — 测试线程捕获
            error.append(exc)

    t = threading.Thread(target=reader, daemon=True)
    t.start()
    assert ready.wait(timeout=5.0), "未收到 snapshot"

    # 直接模拟进入 waiting_approval（不依赖真实 LLM 工具审批）
    state = hub._get(tid)
    assert state is not None
    pending = PendingApproval(id="ap1", thread_id=tid, reason="危险命令")
    with hub._lock:
        hub.approvals[pending.id] = pending
    with state.lock:
        prev = state.status
        state.status = "waiting_approval"
    hub._emit_status(state, prev, approval_id=pending.id, reason="危险命令")

    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline and not any(
        r.get("status") == "waiting_approval" for r in received
    ):
        time.sleep(0.05)
    assert not error, error
    hit = next(r for r in received if r.get("status") == "waiting_approval")
    assert hit["thread_id"] == tid
    assert hit.get("approval_id") == "ap1"
    assert hit.get("prev_status") in {None, "idle", "running"}


def test_threads_stream_done_and_error(hub_server) -> None:
    hub, base = hub_server
    token = _token(hub)
    h = _headers(token)

    with httpx.Client(timeout=5.0) as client:
        tid = client.post(f"{base}/v1/threads", headers=h, json={"title": "SSE-完成"}).json()["id"]

    received: list[dict] = []
    ready = threading.Event()
    stop = threading.Event()

    def reader() -> None:
        with httpx.Client(timeout=None) as client:
            with client.stream(
                "GET",
                f"{base}/v1/threads/stream",
                headers={"X-Lingshu-Token": token},
            ) as resp:
                assert resp.status_code == 200
                buf = ""
                for chunk in resp.iter_text():
                    if stop.is_set():
                        return
                    buf += chunk
                    while "\n\n" in buf:
                        block, buf = buf.split("\n\n", 1)
                        for event, data, _c in _parse_sse_frames(block + "\n\n"):
                            if event == "snapshot":
                                ready.set()
                            if event == "thread_status" and isinstance(data, dict):
                                received.append(data)

    t = threading.Thread(target=reader, daemon=True)
    t.start()
    assert ready.wait(timeout=5.0)

    state = hub._get(tid)
    assert state is not None
    with state.lock:
        prev = state.status
        state.status = "running"
    hub._emit_status(state, prev)
    with state.lock:
        prev = state.status
        state.status = "idle"
    hub._emit_status(state, prev)
    with state.lock:
        prev = state.status
        state.status = "error"
    hub._emit_status(state, prev)

    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        statuses = {r.get("status") for r in received if r.get("thread_id") == tid}
        if "idle" in statuses and "error" in statuses:
            break
        time.sleep(0.05)
    stop.set()
    statuses = {r.get("status") for r in received if r.get("thread_id") == tid}
    assert "idle" in statuses
    assert "error" in statuses


def test_threads_stream_push_on_real_confirm_path(hub_server) -> None:
    """走 hub._confirm 真实路径时也应广播 waiting_approval。"""
    hub, base = hub_server
    token = _token(hub)
    h = _headers(token)

    with httpx.Client(timeout=5.0) as client:
        tid = client.post(f"{base}/v1/threads", headers=h, json={"title": "SSE-confirm"}).json()["id"]

    state = hub._get(tid)
    assert state is not None

    received: list[dict] = []
    ready = threading.Event()

    def reader() -> None:
        with httpx.Client(timeout=None) as client:
            with client.stream(
                "GET",
                f"{base}/v1/threads/stream",
                headers={"X-Lingshu-Token": token},
            ) as resp:
                buf = ""
                for chunk in resp.iter_text():
                    buf += chunk
                    while "\n\n" in buf:
                        block, buf = buf.split("\n\n", 1)
                        for event, data, _c in _parse_sse_frames(block + "\n\n"):
                            if event == "snapshot":
                                ready.set()
                            if event == "thread_status" and isinstance(data, dict):
                                received.append(data)
                                if data.get("status") == "waiting_approval":
                                    return

    t = threading.Thread(target=reader, daemon=True)
    t.start()
    assert ready.wait(timeout=5.0)

    def confirm_in_bg() -> None:
        # _confirm 会阻塞等待审批；另线程拒绝以结束
        def deny_soon() -> None:
            time.sleep(0.2)
            with hub._lock:
                pending = [a for a in hub.approvals.values() if a.thread_id == tid]
            for a in pending:
                a.allowed = False
                a.event.set()

        threading.Thread(target=deny_soon, daemon=True).start()
        hub._confirm(state, "rm -rf /tmp/x")

    threading.Thread(target=confirm_in_bg, daemon=True).start()

    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline and not any(
        r.get("status") == "waiting_approval" for r in received
    ):
        time.sleep(0.05)
    assert any(r.get("status") == "waiting_approval" and r.get("thread_id") == tid for r in received)
