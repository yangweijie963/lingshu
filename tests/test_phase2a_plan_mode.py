"""Phase 2A：计划模式只读硬约束（不动 safety.py）。"""

from __future__ import annotations

import json
from pathlib import Path

from lingshu.config import Settings
from lingshu.plan_mode import (
    PLAN_ALLOWED_TOOLS,
    inject_plan_prompt,
    is_plan_tool_allowed,
    is_readonly_shell,
    looks_like_plan_output,
)
from lingshu.tools.base import ToolContext
from lingshu.tools import build_registry as build_reg


def test_plan_allowed_tools():
    assert "read_file" in PLAN_ALLOWED_TOOLS
    assert "read_terminal" in PLAN_ALLOWED_TOOLS
    assert "write_file" not in PLAN_ALLOWED_TOOLS
    assert "run_shell" not in PLAN_ALLOWED_TOOLS
    assert is_plan_tool_allowed("grep")
    assert not is_plan_tool_allowed("str_replace")


def test_readonly_shell_heuristics():
    assert is_readonly_shell("git status")
    assert is_readonly_shell("git diff --stat")
    assert not is_readonly_shell("rm -rf tmp")
    assert not is_readonly_shell("git commit -am x")
    assert not is_readonly_shell("echo hi > out.txt")


def test_plan_mode_blocks_write_tools(tmp_path: Path):
    reg = build_reg()
    ctx = ToolContext(workdir=tmp_path, plan_mode=True, auto_approve=True)
    (tmp_path / "a.txt").write_text("hello", encoding="utf-8")
    out = reg.execute(ctx, "write_file", {"path": "a.txt", "content": "x"})
    data = json.loads(out)
    assert data["ok"] is False
    assert "计划模式" in data["error"]

    out2 = reg.execute(ctx, "run_shell", {"command": "echo hi"})
    data2 = json.loads(out2)
    assert data2["ok"] is False

    out3 = reg.execute(ctx, "read_file", {"path": "a.txt"})
    data3 = json.loads(out3)
    assert data3["ok"] is True


def test_inject_plan_prompt_idempotent():
    msgs = [{"role": "system", "content": "base"}]
    inject_plan_prompt(msgs)
    inject_plan_prompt(msgs)
    assert msgs[0]["content"].count("【计划模式 — 强制只读】") == 1


def test_looks_like_plan_output():
    assert looks_like_plan_output("## 目标\n做好功能\n## 步骤\n1. 改文件\n## 涉及文件\na.py\n## 验证\n跑测试")
    assert not looks_like_plan_output("好的")
