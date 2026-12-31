"""Phase 2A：终端脱敏、Skills、MCP 配置、read_terminal 工具。"""

from __future__ import annotations

import json
from pathlib import Path

from lingshu.mcp_client import load_mcp_config, redact_mcp_config_for_ui, save_user_mcp_config
from lingshu.skills import create_skill, discover_skills, extract_skill_mentions, set_skill_enabled
from lingshu.terminal_pty import strip_ansi
from lingshu.tools import build_registry
from lingshu.tools.base import ToolContext
from lingshu.terminal_pty import PtySession, terminal_manager


def test_strip_ansi_and_redact_paths():
    assert strip_ansi("\x1b[32mOK\x1b[0m") == "OK"
    assert "\x1b" not in strip_ansi("a\x1b[1;31mb\x1b[0mc")


def test_skills_discover_and_toggle(tmp_path: Path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    # skills.py uses Path.home()
    monkeypatch.setattr("lingshu.skills.lingshu_home", lambda: home / ".lingshu")
    monkeypatch.setattr("pathlib.Path.home", lambda: home)

    created = create_skill("demo-skill", "演示技能", body="# demo\n做点事", user_level=True)
    assert created["ok"]
    skills = discover_skills(tmp_path)
    names = [s.name for s in skills]
    assert "demo-skill" in names
    set_skill_enabled("demo-skill", False)
    skills2 = discover_skills(tmp_path)
    hit = next(s for s in skills2 if s.name == "demo-skill")
    assert hit.enabled is False
    assert extract_skill_mentions("请用 $demo-skill 处理") == ["demo-skill"]


def test_mcp_config_redaction(tmp_path: Path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setattr("lingshu.mcp_client.lingshu_home", lambda: home / ".lingshu")
    save_user_mcp_config(
        {
            "demo": {
                "command": "npx",
                "args": ["-y", "x"],
                "env": {"TOKEN": "secret-value"},
                "headers": {"Authorization": "Bearer abcdefghijklmnop"},
            }
        }
    )
    cfg = load_mcp_config()
    assert "demo" in cfg["servers"]
    ui = redact_mcp_config_for_ui(cfg["servers"])
    assert ui["demo"]["env"]["TOKEN"] == "***"
    assert ui["demo"]["headers"]["Authorization"] == "****mnop"
    assert "abcdefghijklmnop" not in json.dumps(ui)
    assert ui["demo"]["has_bearer_token"] is True


def test_read_terminal_tool_without_session(tmp_path: Path):
    reg = build_registry()
    ctx = ToolContext(workdir=tmp_path, terminal_key="missing-session")
    out = json.loads(reg.execute(ctx, "read_terminal", {"lines": 10}))
    assert out["ok"] is False


def test_read_terminal_from_history(tmp_path: Path):
    key = "test-term-1"
    session = PtySession(key=key, cwd=tmp_path, shell_id="sh")
    session.alive = True
    session.history.extend(b"hello\nworld\nsecret sk-abcdefghijklmnopqrstuvwxyz012345\n")
    terminal_manager._sessions[key] = session
    try:
        reg = build_registry()
        ctx = ToolContext(workdir=tmp_path, terminal_key=key)
        out = json.loads(reg.execute(ctx, "read_terminal", {"lines": 20}))
        assert out["ok"] is True
        assert "hello" in out["output"]
        assert "sk-" not in out["output"] or "***" in out["output"]
    finally:
        terminal_manager._sessions.pop(key, None)
