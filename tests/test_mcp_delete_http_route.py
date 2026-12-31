"""E2E：通过真实 HTTP Handler 删除 MCP 服务器，校验路径段下标与落盘。"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from urllib.parse import quote

import httpx
import pytest

from lingshu.config import Settings
from lingshu.hub import LingshuHub
from lingshu.pairing import PairingStore
from lingshu.serve import create_server
from lingshu.serve_phase2a import _mcp_server_name, _parts


@pytest.fixture()
def hub_server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr("pathlib.Path.home", lambda: home)
    monkeypatch.setattr("lingshu.mcp_client.lingshu_home", lambda: home / ".lingshu")

    settings = Settings(workdir=tmp_path / "ws", model="gpt-test", api_key="")
    (tmp_path / "ws").mkdir()
    pairing = PairingStore(path=tmp_path / "companion.json")
    hub = LingshuHub(settings, mock=True, pairing=pairing)
    httpd = create_server(hub, host="127.0.0.1", port=0)
    port = httpd.server_address[1]
    httpd.listen_port = port
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    try:
        yield hub, base, home
    finally:
        httpd.shutdown()
        httpd.server_close()


def _headers(hub: LingshuHub) -> dict[str, str]:
    return {"X-Lingshu-Token": hub.pairing.ensure_desktop_token()}


def test_mcp_server_name_path_index():
    assert _parts("/v1/mcp/servers/r2-http-probe")[3] == "servers"
    assert _parts("/v1/mcp/servers/r2-http-probe")[4] == "r2-http-probe"
    assert _mcp_server_name("/v1/mcp/servers/r2-http-probe") == "r2-http-probe"
    assert _mcp_server_name("/v1/mcp/servers/r2-http-probe/enabled") == "r2-http-probe"
    assert _mcp_server_name("/v1/mcp/servers/r2-http-probe/test") == "r2-http-probe"
    assert _mcp_server_name("/v1/mcp/servers/" + quote("name with space")) == "name with space"
    # 旧错误下标会得到 "servers"
    assert _mcp_server_name("/v1/mcp/servers/r2-http-probe") != "servers"


def test_delete_mcp_server_via_http_removes_disk_and_list(hub_server) -> None:
    hub, base, home = hub_server
    name = "r2-http-probe"
    headers = _headers(hub)

    with httpx.Client(timeout=10.0) as client:
        create = client.post(
            f"{base}/v1/mcp/servers",
            headers=headers,
            json={
                "name": name,
                "scope": "user",
                "config": {
                    "url": "http://127.0.0.1:18923/mcp",
                    "bearer_token": "SECRET_MCP_TOKEN_7211093",
                },
            },
        )
        assert create.status_code == 200, create.text
        listed = client.get(f"{base}/v1/mcp/servers", headers=headers)
        assert listed.status_code == 200
        names = {s["name"] for s in listed.json().get("servers") or []}
        assert name in names

        disk = json.loads((home / ".lingshu" / "mcp.json").read_text(encoding="utf-8"))
        assert name in (disk.get("mcpServers") or {})

        deleted = client.delete(f"{base}/v1/mcp/servers/{name}", headers=headers)
        assert deleted.status_code == 200, deleted.text
        body = deleted.json()
        assert body.get("ok") is True
        assert body.get("name") == name
        assert body.get("name") != "servers"

        listed2 = client.get(f"{base}/v1/mcp/servers", headers=headers)
        assert listed2.status_code == 200
        names2 = {s["name"] for s in listed2.json().get("servers") or []}
        assert name not in names2

        disk2 = json.loads((home / ".lingshu" / "mcp.json").read_text(encoding="utf-8"))
        assert name not in (disk2.get("mcpServers") or {})


def test_delete_mcp_server_url_encoded_name(hub_server) -> None:
    hub, base, home = hub_server
    # Use a name that needs encoding in the URL path
    real_name = "probe spaced"
    headers = _headers(hub)
    with httpx.Client(timeout=10.0) as client:
        create = client.post(
            f"{base}/v1/mcp/servers",
            headers=headers,
            json={"name": real_name, "config": {"command": "echo", "args": ["hi"]}},
        )
        assert create.status_code == 200, create.text
        deleted = client.delete(
            f"{base}/v1/mcp/servers/{quote(real_name, safe='')}",
            headers=headers,
        )
        assert deleted.status_code == 200, deleted.text
        assert deleted.json().get("name") == real_name
        disk = json.loads((home / ".lingshu" / "mcp.json").read_text(encoding="utf-8"))
        assert real_name not in (disk.get("mcpServers") or {})
