"""PyInstaller GUI 入口：启动灵枢桌面端（无控制台窗口）。"""

from __future__ import annotations

import multiprocessing
import sys
import traceback


def _notify_fatal(message: str) -> None:
    """启动失败时尽量弹出 Win32 MessageBox，避免窗口化进程静默退出。"""
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(  # type: ignore[attr-defined]
                0,
                message[:2000],
                "灵枢",
                0x10,  # MB_ICONERROR
            )
            return
        except Exception:
            pass
    try:
        sys.stderr.write(message + "\n")
    except Exception:
        pass


def main() -> int:
    multiprocessing.freeze_support()
    try:
        # 等价于 ``lingshu desktop``；保留用户传入的 -w / --mock / --no-open 等参数
        from lingshu.desktop import main as desktop_main

        desktop_main()
        return 0
    except SystemExit as exc:
        code = exc.code
        if code is None:
            return 0
        if isinstance(code, int):
            return code
        _notify_fatal(str(code))
        return 1
    except Exception:
        _notify_fatal("灵枢电脑端启动失败：\n\n" + traceback.format_exc())
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
