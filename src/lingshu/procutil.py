"""子进程辅助：Windows 无控制台启动标志等。"""

from __future__ import annotations

import subprocess
import sys
from typing import Any


def windows_no_window_kwargs() -> dict[str, Any]:
    """在 Windows 上隐藏子进程控制台窗口（pythonw 场景尤为重要）。

    ``pythonw.exe`` 自身没有控制台；若 ``subprocess`` 启动 ``git`` / ``cmd``
    时不带 ``CREATE_NO_WINDOW``，系统会为每个子进程弹出可见黑框并抢焦点。
    非 Windows 返回空 dict，可直接 ``subprocess.run(..., **windows_no_window_kwargs())``。
    """
    if sys.platform != "win32":
        return {}
    # 3.7+ 提供 CREATE_NO_WINDOW；旧解释器回退到常量 0x08000000
    flag = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    return {"creationflags": flag}
