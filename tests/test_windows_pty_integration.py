"""Windows ConPTY 集成测试；非 Windows 上跳过。"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows ConPTY only")


def test_normalize_windows_terminal_input_cr():
    from lingshu.terminal_pty import normalize_windows_terminal_input

    assert normalize_windows_terminal_input(b"echo hi\n") == b"echo hi\r"
    assert normalize_windows_terminal_input(b"echo hi\r\n") == b"echo hi\r"
    assert normalize_windows_terminal_input(b"echo hi\r") == b"echo hi\r"


def test_win_pty_cmd_echo_and_read_terminal(tmp_path: Path):
    from lingshu.terminal_pty import terminal_manager
    from lingshu.tools import build_registry
    from lingshu.tools.base import ToolContext
    import json

    key = "pytest-win-cmd"
    terminal_manager.close(key)
    session = terminal_manager.get_or_create(key, tmp_path, shell="cmd", cols=80, rows=24)
    time.sleep(0.5)
    session.write("echo P2A_PTY_OK\r")
    deadline = time.time() + 12
    out = ""
    while time.time() < deadline:
        out = session.read_plain_lines(100)
        if "P2A_PTY_OK" in out:
            break
        time.sleep(0.15)
    assert "P2A_PTY_OK" in out, out
    session.write("\x03")
    time.sleep(0.2)
    assert session.alive
    reg = build_registry()
    payload = json.loads(reg.execute(ToolContext(workdir=tmp_path, terminal_key=key), "read_terminal", {"lines": 50}))
    assert payload["ok"] is True
    assert "P2A_PTY_OK" in payload["output"]
    terminal_manager.close(key)
