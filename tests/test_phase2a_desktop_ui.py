"""Phase 2A 桌面 UI 静态验收：终端 / 计划模式 / Worktree / 插件入口。"""

from __future__ import annotations

from pathlib import Path


def test_phase2a_desktop_markers():
    root = Path(__file__).resolve().parents[1]
    html = (root / "src/lingshu/desktop_ui/index.html").read_text(encoding="utf-8")
    js = (root / "src/lingshu/desktop_ui/app.js").read_text(encoding="utf-8")
    css = (root / "src/lingshu/desktop_ui/app.css").read_text(encoding="utf-8")

    # xterm 本地打包，无 CDN
    assert "vendor/xterm/xterm.js" in html
    assert "vendor/xterm/xterm-addon-fit.js" in html
    assert "cdn." not in html.lower()
    assert (root / "src/lingshu/desktop_ui/vendor/xterm/xterm.js").is_file()

    # 终端快捷键与入口
    assert "Ctrl+J" in html or "Ctrl+J" in js
    assert "btn-toggle-terminal" in html
    assert "ensurePtyTerminal" in js
    assert "setting-default-terminal" in html

    # 计划模式
    assert "plan-mode-badge" in html
    assert "toggle-plan-mode" in js
    assert "/plan" in js
    assert "Shift+Tab" in js
    assert "approve_execute" in js

    # Worktree
    assert "btn-mode-worktree" in html
    assert "/worktree" in js
    assert 'mode === "worktree"' in js or "mode: \"worktree\"" in js or "worktree" in js

    # 插件三标签
    assert "plugins-skills" in html
    assert "plugins-mcp" in html
    assert "plugins-installed" in html
    assert "alert(" not in js
    assert "confirm(" not in js

    assert ".xterm-host" in css
    assert ".plan-mode-bar" in css


def test_android_apk_workflow_exists():
    root = Path(__file__).resolve().parents[1]
    wf = root / ".github/workflows/build-android-apk.yml"
    text = wf.read_text(encoding="utf-8")
    assert "testDebugUnitTest" in text
    assert "assembleDebug" in text
    assert "upload-artifact" in text
    assert "ANDROID_KEYSTORE_BASE64" in text
    assert "workflow_dispatch" in text
