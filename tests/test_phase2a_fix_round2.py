"""Phase 2A 第二轮实机缺陷修复回归：MCP / Worktree 路径 / 插件 Skills / 终端输入规范化。"""

from __future__ import annotations

import json
import os
from pathlib import Path
from urllib.request import Request

import pytest

from lingshu.mcp_client import (
    McpManager,
    _HttpJsonRpc,
    is_loopback_url,
    is_masked_secret,
    mask_secret,
    merge_preserving_secrets,
    redact_mcp_config_for_ui,
    save_user_mcp_config,
)
from lingshu.plugins import import_plugin, list_installed_plugins, set_plugin_enabled, uninstall_plugin
from lingshu.skills import discover_skills
from lingshu.terminal_pty import normalize_windows_terminal_input
from lingshu.worktree import (
    create_worktree,
    handoff_to_local,
    is_git_repo,
    is_under_directory,
    normalize_fs_path,
    paths_equal,
    remove_worktree,
)
from lingshu.procutil import windows_no_window_kwargs
import subprocess


def _git_init(repo: Path) -> None:
    subprocess.run(["git", "init"], cwd=str(repo), check=True, capture_output=True, **windows_no_window_kwargs())
    subprocess.run(
        ["git", "config", "user.email", "test@lingshu.local"],
        cwd=str(repo),
        check=True,
        capture_output=True,
        **windows_no_window_kwargs(),
    )
    subprocess.run(
        ["git", "config", "user.name", "Lingshu Test"],
        cwd=str(repo),
        check=True,
        capture_output=True,
        **windows_no_window_kwargs(),
    )
    (repo / "README.md").write_text("hi\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=str(repo), check=True, capture_output=True, **windows_no_window_kwargs())
    subprocess.run(
        ["git", "commit", "-m", "init"],
        cwd=str(repo),
        check=True,
        capture_output=True,
        **windows_no_window_kwargs(),
    )


def test_mask_bearer_token_and_preserve_on_edit():
    secret = "SECRET_MCP_TOKEN_7211093"
    masked = mask_secret(secret)
    assert masked == "****1093"
    assert "SECRET" not in masked
    ui = redact_mcp_config_for_ui(
        {"demo": {"url": "http://127.0.0.1:9/mcp", "bearer_token": secret}}
    )
    assert ui["demo"]["bearer_token"] == "****1093"
    assert ui["demo"]["has_bearer_token"] is True
    assert is_masked_secret(masked, secret)
    merged = merge_preserving_secrets(
        {"url": "http://127.0.0.1:9/mcp", "bearer_token": masked},
        {"url": "http://127.0.0.1:9/mcp", "bearer_token": secret},
    )
    assert merged["bearer_token"] == secret


def test_loopback_bypasses_proxy():
    assert is_loopback_url("http://127.0.0.1:18923/mcp")
    assert is_loopback_url("http://localhost:8080/mcp")
    assert is_loopback_url("http://[::1]:8080/mcp")
    assert not is_loopback_url("https://example.com/mcp")
    client = _HttpJsonRpc("http://127.0.0.1:18923/mcp", {"Authorization": "Bearer x"})
    assert client._loopback is True
    assert client._opener is not None


def test_mcp_delete_persists_and_enabled_toggle(tmp_path: Path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr("lingshu.mcp_client.lingshu_home", lambda: home / ".lingshu")
    monkeypatch.setattr("pathlib.Path.home", lambda: home)

    mgr = McpManager()
    mgr.upsert_server(
        "p2a-stdio",
        {"command": "python", "args": ["-c", "pass"], "enabled": True},
        scope="user",
    )
    mgr.upsert_server(
        "p2a-http",
        {"url": "http://127.0.0.1:18923/mcp", "bearer_token": "SECRET_MCP_TOKEN_7211093", "enabled": True},
        scope="user",
    )
    listed = mgr.list_servers()
    http = next(s for s in listed if s["name"] == "p2a-http")
    assert "SECRET" not in json.dumps(http)
    assert http["config"]["bearer_token"] == "****1093"

    # 启停两次不应 404
    mgr.set_enabled("p2a-http", False)
    mgr.set_enabled("p2a-http", True)
    mgr.set_enabled("p2a-http", False)
    again = mgr.set_enabled("p2a-http", True)
    assert again["ok"] is True
    assert again["enabled"] is True

    disk = json.loads((home / ".lingshu" / "mcp.json").read_text(encoding="utf-8"))
    assert "p2a-stdio" in (disk.get("mcpServers") or {})
    mgr.delete_server("p2a-stdio", scope="user")
    mgr.delete_server("p2a-http", scope="user")
    disk2 = json.loads((home / ".lingshu" / "mcp.json").read_text(encoding="utf-8"))
    servers = disk2.get("mcpServers") or {}
    assert "p2a-stdio" not in servers
    assert "p2a-http" not in servers
    names = {s["name"] for s in mgr.list_servers()}
    assert "p2a-stdio" not in names
    assert "p2a-http" not in names


def test_worktree_path_normcase_and_handoff(tmp_path: Path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git_init(repo)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr("pathlib.Path.home", lambda: home)

    info = create_worktree(repo, "handoff01", run_setup=False)
    wt = Path(info["path"])
    assert is_git_repo(wt)
    # 模拟 Windows 风格大小写差异的路径比较
    assert paths_equal(wt, Path(os.path.normcase(str(wt))))
    assert is_under_directory(wt, home / ".lingshu" / "worktrees")

    (wt / "extra.txt").write_text("from-wt\n", encoding="utf-8")
    result = handoff_to_local(repo, wt, strategy="merge")
    assert result["ok"] is True
    assert (repo / "extra.txt").read_text(encoding="utf-8") == "from-wt\n"

    # 带大小写/resolve 差异的路径仍可 handoff（幂等：主仓已有改动会拒绝，这里再开新 wt）
    info2 = create_worktree(repo, "handoff02", run_setup=False)
    wt2 = Path(info2["path"])
    (wt2 / "extra2.txt").write_text("x\n", encoding="utf-8")
    # 使用 normalize 后的路径字符串
    weird = normalize_fs_path(wt2)
    result2 = handoff_to_local(repo, weird, strategy="merge")
    assert result2["ok"] is True

    remove_worktree(repo, wt, force=True)
    remove_worktree(repo, wt2, force=True)


def test_plugin_skills_removed_on_uninstall(tmp_path: Path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr("pathlib.Path.home", lambda: home)
    monkeypatch.setattr("lingshu.skills.lingshu_home", lambda: home / ".lingshu")
    monkeypatch.setattr("lingshu.mcp_client.lingshu_home", lambda: home / ".lingshu")

    plugin_src = tmp_path / "P2A-Sample-Plugin"
    (plugin_src / ".lingshu-plugin").mkdir(parents=True)
    (plugin_src / ".lingshu-plugin" / "plugin.json").write_text(
        json.dumps({"name": "P2A-Sample-Plugin", "version": "1.0.0", "description": "probe"}),
        encoding="utf-8",
    )
    skill_dir = plugin_src / "skills" / "plugin-probe-skill"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: plugin-probe-skill\ndescription: probe skill\n---\n\n# probe\n",
        encoding="utf-8",
    )

    imported = import_plugin(plugin_src)
    assert imported["ok"] is True
    names = [s.name for s in discover_skills(tmp_path)]
    assert "plugin-probe-skill" in names

    # 模拟旧版曾复制到用户 skills
    legacy = home / ".lingshu" / "skills" / "plugin-probe-skill"
    legacy.mkdir(parents=True)
    (legacy / "SKILL.md").write_text((skill_dir / "SKILL.md").read_text(encoding="utf-8"), encoding="utf-8")

    set_plugin_enabled(imported["id"], False)
    names_off = [s.name for s in discover_skills(tmp_path)]
    assert "plugin-probe-skill" not in names_off
    assert not legacy.exists()

    set_plugin_enabled(imported["id"], True)
    assert "plugin-probe-skill" in [s.name for s in discover_skills(tmp_path)]

    uninstall_plugin(imported["id"])
    assert "plugin-probe-skill" not in [s.name for s in discover_skills(tmp_path)]
    assert not any(p["id"] == imported["id"] for p in list_installed_plugins())


def test_normalize_terminal_input_helper_on_linux():
    # 非 Windows 保持原样；逻辑本身可单测
    data = b"echo hi\n"
    out = normalize_windows_terminal_input(data)
    if os.name == "nt" or sys_platform_is_win():
        assert out == b"echo hi\r"
    else:
        assert out == data


def sys_platform_is_win() -> bool:
    import sys

    return sys.platform == "win32"


def test_delete_thread_closes_pty_before_worktree(tmp_path: Path, monkeypatch):
    from lingshu.config import Settings
    from lingshu.hub import LingshuHub
    from lingshu.pairing import PairingStore
    from lingshu.terminal_pty import terminal_manager

    repo = tmp_path / "repo"
    repo.mkdir()
    _git_init(repo)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr("pathlib.Path.home", lambda: home)

    hub = LingshuHub(
        Settings(workdir=repo, api_key="test"),
        mock=True,
        threads_path=tmp_path / "threads.json",
        pairing=PairingStore(path=tmp_path / "pairing.json"),
    )
    wt = hub.create_thread("wt", mode="worktree", run_setup=False)
    tid = wt["id"]
    # 打开终端会话
    if __import__("sys").platform != "win32":
        hub.terminal_open(tid)
        assert terminal_manager.get(tid) is not None
    closed = {"n": 0}
    orig = terminal_manager.close

    def _close(key):
        closed["n"] += 1
        return orig(key)

    monkeypatch.setattr(terminal_manager, "close", _close)
    result = hub.delete_thread(tid, cleanup_worktree=True)
    assert closed["n"] >= 1
    assert result.get("ok") is True
    assert not Path(wt["worktree_path"]).exists()
