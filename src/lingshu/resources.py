"""打包与运行时资源路径：同时支持可编辑安装与 PyInstaller 冻结包。"""

from __future__ import annotations

import sys
from pathlib import Path


def is_frozen() -> bool:
    """是否运行在 PyInstaller（或同类）冻结可执行文件中。"""
    return bool(getattr(sys, "frozen", False))


def get_meipass() -> Path | None:
    """冻结包解压/资源根目录（``sys._MEIPASS``）；非冻结返回 ``None``。"""
    if not is_frozen():
        return None
    raw = getattr(sys, "_MEIPASS", None)
    if not raw:
        return None
    return Path(raw)


def get_package_dir() -> Path:
    """``lingshu`` 包目录：冻结时优先 ``_MEIPASS/lingshu``，否则为源码包路径。"""
    meipass = get_meipass()
    if meipass is not None:
        bundled = meipass / "lingshu"
        if bundled.is_dir():
            return bundled
        return meipass
    return Path(__file__).resolve().parent


def get_desktop_ui_dir() -> Path:
    """桌面 UI 静态资源目录（``index.html`` / ``app.js`` / ``app.css`` 等）。

    - 普通安装 / 可编辑安装：``<package>/desktop_ui``
    - PyInstaller 冻结包：``sys._MEIPASS/desktop_ui`` 或 ``sys._MEIPASS/lingshu/desktop_ui``
    """
    meipass = get_meipass()
    if meipass is not None:
        for candidate in (
            meipass / "desktop_ui",
            meipass / "lingshu" / "desktop_ui",
        ):
            if candidate.is_dir():
                return candidate
        # 约定位置（即便尚未落盘，便于调用方拼路径 / 报错）
        return meipass / "desktop_ui"
    return Path(__file__).resolve().parent / "desktop_ui"


def get_desktop_icon_path() -> Path:
    """``lingshu.ico`` 的约定路径（位于桌面 UI 资源目录下）。

    不保证文件一定存在；调用方应自行 ``Path.is_file()`` 检查。
    """
    return get_desktop_ui_dir() / "lingshu.ico"
