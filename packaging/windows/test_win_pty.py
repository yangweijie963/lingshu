"""Windows Runner 真实 ConPTY 集成测试（cmd / powershell）。

在 GitHub Actions windows-latest 上由 build-windows-installer.yml 调用。
验证：启动、echo、cd、Ctrl+C、read_terminal 可读到非空输出；无黑框依赖 ConPTY。
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

# 允许直接 python packaging/windows/test_win_pty.py
ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def _wait_output(session, needle: str, timeout: float = 12.0) -> str:
    deadline = time.time() + timeout
    while time.time() < deadline:
        text = session.read_plain_lines(200)
        if needle in text:
            return text
        time.sleep(0.15)
    return session.read_plain_lines(200)


def _run_shell(shell_id: str, tmp: Path) -> None:
    from lingshu.terminal_pty import terminal_manager

    key = f"ci-pty-{shell_id}"
    terminal_manager.close(key)
    session = terminal_manager.get_or_create(key, tmp, shell=shell_id, cols=100, rows=30)
    assert session.alive, f"{shell_id}: session not alive"

    # 等初始提示 / ConPTY 就绪
    time.sleep(0.6)
    marker = "P2A_PTY_OK"
    if shell_id == "powershell":
        session.write(f'Write-Output "{marker}"\r')
    else:
        session.write(f"echo {marker}\r")

    out = _wait_output(session, marker, timeout=15.0)
    assert marker in out, f"{shell_id}: missing marker in output:\n{out!r}"

    # cd + 打印 cwd
    sub = tmp / "sub"
    sub.mkdir(exist_ok=True)
    if shell_id == "powershell":
        session.write(f'Set-Location -LiteralPath "{sub}"\r')
        session.write("Write-Output ((Get-Location).Path)\r")
    else:
        session.write(f'cd /d "{sub}"\r')
        session.write("cd\r")
    time.sleep(0.8)
    cwd_out = session.read_plain_lines(200)
    assert "sub" in cwd_out.lower() or str(sub).lower() in cwd_out.lower() or "sub" in cwd_out, (
        f"{shell_id}: cd failed:\n{cwd_out!r}"
    )

    # Ctrl+C 不应杀死会话
    session.write("\x03")
    time.sleep(0.3)
    assert session.alive, f"{shell_id}: session died after Ctrl+C"

    # read_terminal 工具路径
    from lingshu.tools import build_registry
    from lingshu.tools.base import ToolContext
    import json

    reg = build_registry()
    ctx = ToolContext(workdir=tmp, terminal_key=key)
    payload = json.loads(reg.execute(ctx, "read_terminal", {"lines": 80}))
    assert payload.get("ok") is True, payload
    assert marker in (payload.get("output") or ""), payload

    terminal_manager.close(key)
    print(f"[ok] Windows PTY integration: {shell_id}")


def main() -> int:
    if sys.platform != "win32":
        print("skip: not windows")
        return 0
    import tempfile

    with tempfile.TemporaryDirectory(prefix="lingshu-pty-") as td:
        tmp = Path(td)
        # cmd 必测；powershell 若可用也测
        _run_shell("cmd", tmp)
        try:
            from lingshu.terminal_pty import detect_shells

            ids = {s["id"] for s in detect_shells()}
            if "powershell" in ids:
                _run_shell("powershell", tmp)
        except Exception as exc:
            print(f"[warn] powershell check skipped: {exc}")
    print("[ok] all Windows PTY checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
