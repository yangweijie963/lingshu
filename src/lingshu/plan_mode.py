"""计划模式 Plan Mode：只读规划强约束（工具调度层拦截，不动 safety.py）。"""

from __future__ import annotations

import re
from typing import Any

# 计划模式下允许的只读工具
PLAN_ALLOWED_TOOLS = frozenset(
    {
        "read_file",
        "glob",
        "grep",
        "git_status",
        "git_diff",
        "read_terminal",
    }
)

# 明确禁止的写入类工具
PLAN_BLOCKED_TOOLS = frozenset(
    {
        "write_file",
        "str_replace",
        "delete_file",
        "run_shell",  # 默认禁止；只读 git 已有专用工具
    }
)

# run_shell 若被绕过注册，仍拦截写盘/非只读命令
_READONLY_SHELL_PREFIXES = (
    "git status",
    "git diff",
    "git log",
    "git show",
    "git rev-parse",
    "git branch",
    "git remote",
    "ls",
    "dir",
    "pwd",
    "cat ",
    "type ",
    "head ",
    "tail ",
    "wc ",
    "file ",
    "which ",
    "where ",
    "echo ",
    "rg ",
    "grep ",
    "find ",
    "stat ",
    "test ",
    "python -c \"print",
    "python -c 'print",
)

_WRITE_SHELL_HINTS = re.compile(
    r"(?:\b(?:rm|del|erase|move|mv|cp|copy|mkdir|md|rmdir|rd|touch|chmod|chown|"
    r"tee|dd|truncate|ln|link|install|sed\s+-i|perl\s+-i|npm\s+install|pip\s+install|"
    r"git\s+(?:add|commit|push|checkout|switch|merge|rebase|reset|clean|stash|worktree)|"
    r"Set-Content|Out-File|Remove-Item|New-Item|Move-Item|Copy-Item)\b|"
    r"(?:>>|>\s*[^\s&|]|<\s*[^\s&|]))",
    re.I,
)

PLAN_SYSTEM_APPENDIX = """
【计划模式 — 强制只读】
你当前处于计划模式。必须遵守：
1. 只使用只读工具收集上下文（read_file / glob / grep / git_status / git_diff / read_terminal）。
2. 禁止任何写入、修改、删除文件或会改动磁盘/仓库状态的 shell 命令。
3. 若信息不足，先向用户澄清问题。
4. 最终输出一份结构化可执行计划，包含：
   - 目标
   - 分步改动（每步做什么）
   - 涉及文件
   - 验证方式
不要开始实施改动；等用户批准后再执行。
"""


def is_plan_tool_allowed(name: str) -> bool:
    return name in PLAN_ALLOWED_TOOLS


def plan_block_message(name: str) -> str:
    return (
        f"计划模式下禁止调用写入/执行类工具「{name}」。"
        "请仅使用只读工具收集上下文并输出结构化计划；"
        "用户批准后会自动退出计划模式再实施。"
    )


def is_readonly_shell(command: str) -> bool:
    cmd = (command or "").strip()
    if not cmd:
        return False
    if _WRITE_SHELL_HINTS.search(cmd):
        return False
    # 管道/链式若含写操作已由 hint 覆盖；允许多条只读用 && 连接的简单情况
    lowered = cmd.lower()
    # 拒绝明显写重定向
    if re.search(r"(^|[\s|;&])>(?!>)", cmd):
        return False
    for prefix in _READONLY_SHELL_PREFIXES:
        if lowered == prefix.strip() or lowered.startswith(prefix):
            return True
    return False


def inject_plan_prompt(messages: list[dict[str, Any]]) -> None:
    """确保 system 消息含计划模式附录（幂等）。"""
    marker = "【计划模式 — 强制只读】"
    if not messages:
        return
    first = messages[0]
    if first.get("role") != "system":
        messages.insert(0, {"role": "system", "content": PLAN_SYSTEM_APPENDIX.strip()})
        return
    content = str(first.get("content") or "")
    if marker in content:
        return
    first["content"] = content.rstrip() + "\n" + PLAN_SYSTEM_APPENDIX


def strip_plan_prompt(messages: list[dict[str, Any]]) -> None:
    marker = "【计划模式 — 强制只读】"
    if not messages:
        return
    first = messages[0]
    if first.get("role") != "system":
        return
    content = str(first.get("content") or "")
    if marker not in content:
        return
    # 去掉附录块
    idx = content.find(marker)
    first["content"] = content[:idx].rstrip()


def looks_like_plan_output(text: str) -> bool:
    """启发式：助手回复是否像结构化计划（用于 UI 展示操作条）。"""
    t = (text or "").strip()
    if len(t) < 40:
        return False
    hits = 0
    for key in ("目标", "步骤", "分步", "涉及文件", "验证", "计划", "Step", "Goals"):
        if key.lower() in t.lower():
            hits += 1
    return hits >= 2
