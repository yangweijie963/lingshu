"""工作区浏览 / 项目列表 / 终端 API。"""

from __future__ import annotations

import sys
import threading
from pathlib import Path

import httpx
import pytest

from lingshu.config import Settings
from lingshu.hub import LingshuHub
from lingshu.pairing import PairingStore
from lingshu.projects import ProjectStore
from lingshu.serve import create_server


@pytest.fixture()
def hub_server(tmp_path: Path):
    settings = Settings(workdir=tmp_path, model="mock-model", api_key="")
    pairing = PairingStore(path=tmp_path / "companion.json")
    projects = ProjectStore(path=tmp_path / "projects.json")
    hub = LingshuHub(settings, mock=True, pairing=pairing, projects=projects)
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


def _token(client: httpx.Client, base: str) -> str:
    client.get(f"{base}/app/")
    boot = client.get(f"{base}/v1/desktop/bootstrap")
    assert boot.status_code == 200
    return boot.json()["token"]


def test_projects_list_and_add(hub_server, tmp_path: Path) -> None:
    hub, base, _port, work = hub_server
    other = tmp_path / "other"
    other.mkdir()
    with httpx.Client(timeout=5.0) as client:
        token = _token(client, base)
        listed = client.get(f"{base}/v1/projects", headers={"X-Lingshu-Token": token})
        assert listed.status_code == 200
        paths = [p["path"] for p in listed.json()["projects"]]
        assert any(Path(p).resolve() == work.resolve() for p in paths)

        added = client.post(
            f"{base}/v1/projects",
            headers={"X-Lingshu-Token": token},
            json={"path": str(other)},
        )
        assert added.status_code == 200
        assert Path(hub.settings.workdir).resolve() == other.resolve()
        paths2 = [Path(p["path"]).resolve() for p in added.json()["projects"]]
        assert other.resolve() in paths2


def test_workspace_files_list_search_and_read(hub_server) -> None:
    _hub, base, _port, work = hub_server
    (work / "readme.md").write_text("# 你好\n", encoding="utf-8")
    sub = work / "src"
    sub.mkdir()
    (sub / "main.py").write_text("print('hi')\n", encoding="utf-8")
    (work / ".git").mkdir()
    (work / ".git" / "config").write_text("x", encoding="utf-8")

    with httpx.Client(timeout=5.0) as client:
        token = _token(client, base)
        h = {"X-Lingshu-Token": token}
        root = client.get(f"{base}/v1/workspace/files", headers=h)
        assert root.status_code == 200
        names = {e["name"] for e in root.json()["entries"]}
        assert "readme.md" in names and "src" in names
        assert ".git" not in names

        searched = client.get(f"{base}/v1/workspace/files", headers=h, params={"q": "main"})
        assert searched.status_code == 200
        assert any(e["path"].endswith("main.py") for e in searched.json()["entries"])

        gbk = work / "log.txt"
        gbk.write_bytes("你好".encode("gbk"))
        file_res = client.get(
            f"{base}/v1/workspace/file",
            headers=h,
            params={"path": "log.txt"},
        )
        assert file_res.status_code == 200
        assert "你好" in file_res.json()["content"]


def test_workspace_path_traversal_blocked(hub_server) -> None:
    _hub, base, _port, _work = hub_server
    with httpx.Client(timeout=5.0) as client:
        token = _token(client, base)
        h = {"X-Lingshu-Token": token}
        bad = client.get(
            f"{base}/v1/workspace/file",
            headers=h,
            params={"path": "../etc/passwd"},
        )
        assert bad.status_code == 400
        assert "越出" in bad.json()["error"]

        bad2 = client.get(
            f"{base}/v1/workspace/files",
            headers=h,
            params={"path": "../../"},
        )
        assert bad2.status_code == 400


def test_workspace_terminal_runs_and_blocks_dangerous(hub_server) -> None:
    _hub, base, _port, work = hub_server
    with httpx.Client(timeout=10.0) as client:
        token = _token(client, base)
        h = {"X-Lingshu-Token": token}
        ok = client.post(
            f"{base}/v1/workspace/terminal",
            headers=h,
            json={"command": f"{sys.executable} -c \"print('LINGSHU_OK')\""},
        )
        assert ok.status_code == 200
        body = ok.json()
        assert body["exit_code"] == 0
        assert "LINGSHU_OK" in body["stdout"]
        assert Path(body["cwd"]).resolve() == work.resolve()

        denied = client.post(
            f"{base}/v1/workspace/terminal",
            headers=h,
            json={"command": "rm -rf /"},
        )
        assert denied.status_code == 400
