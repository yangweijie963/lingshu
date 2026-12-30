"""只读工具：read_terminal — 读取当前会话终端最近输出。"""

from __future__ import annotations

from lingshu.redact import redact_text
from lingshu.terminal_pty import strip_ansi, terminal_manager
from lingshu.tools.base import ToolContext, ToolRegistry, ToolSpec, err, ok


def _read_terminal(ctx: ToolContext, args: dict) -> str:
    n = int(args.get("lines") or args.get("n") or 80)
    n = max(1, min(n, 500))
    key = str(getattr(ctx, "terminal_key", "") or args.get("session") or "")
    if not key:
        # 回退：若上下文未绑定会话，尝试唯一存活会话
        with terminal_manager._lock:
            keys = list(terminal_manager._sessions.keys())
        if len(keys) == 1:
            key = keys[0]
        elif not keys:
            return err("当前没有活动终端会话")
        else:
            return err("未指定终端会话，且存在多个活动终端")
    session = terminal_manager.get(key)
    if session is None or not session.alive:
        return err("终端会话未启动或已结束", session=key)
    text = session.read_plain_lines(n)
    text = redact_text(strip_ansi(text))
    if len(text) > 24_000:
        text = text[-24_000:]
    return ok(session=key, lines=n, cwd=str(session.cwd), output=text)


def register(registry: ToolRegistry) -> None:
    registry.register(
        ToolSpec(
            name="read_terminal",
            description=(
                "读取当前会话集成终端的最近输出（已去除 ANSI 控制码并脱敏密钥）。"
                "用于查看正在运行的 dev server 日志或报错，不执行任何命令。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "lines": {
                        "type": "integer",
                        "description": "读取最近 N 行，默认 80，最大 500",
                    }
                },
            },
            handler=_read_terminal,
        )
    )
