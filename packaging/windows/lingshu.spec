# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller onedir spec：灵枢 Windows 桌面端（Lingshu.exe，无控制台）。"""

from __future__ import annotations

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

SPECDIR = Path(SPEC).resolve().parent  # noqa: F821 — PyInstaller 注入 SPEC
ROOT = SPECDIR.parents[1]
SRC = ROOT / "src"
DESKTOP_UI = SRC / "lingshu" / "desktop_ui"
ICON = DESKTOP_UI / "lingshu.ico"

# 保证分析阶段能 import lingshu
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

hiddenimports = sorted(
    set(
        collect_submodules("lingshu")
        + collect_submodules("webview")
        + collect_submodules("truststore")
        + collect_submodules("winpty")
        + [
            "clr",
            "pythonnet",
            "webview.platforms.edgechromium",
            "webview.platforms.winforms",
            "bottle",
            "proxy_tools",
            "truststore",
            "winpty",
            "pywinpty",
        ]
    )
)

datas = [
    (str(DESKTOP_UI), "desktop_ui"),
]
binaries = []
# pywebview 自带的 JS/HTML 等资源
try:
    datas += collect_data_files("webview")
except Exception:
    pass
# pywinpty / winpty 原生库必须打进安装包，否则 ConPTY 只有初始化转义序列无真实输出
for pkg in ("winpty", "pywinpty"):
    try:
        binaries += collect_dynamic_libs(pkg)
    except Exception:
        pass
    try:
        datas += collect_data_files(pkg)
    except Exception:
        pass

a = Analysis(  # noqa: F821
    [str(SPECDIR / "launcher.py")],
    pathex=[str(SRC)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)  # noqa: F821

exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Lingshu",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,  # GUI：零黑控制台窗口
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ICON) if ICON.is_file() else None,
)

coll = COLLECT(  # noqa: F821
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Lingshu",
)
