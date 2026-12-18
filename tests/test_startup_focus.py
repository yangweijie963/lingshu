"""回归：桌面启动时键盘焦点应落在 #chat-input，而非 #launcher-search。"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_JS = ROOT / "src" / "lingshu" / "desktop_ui" / "app.js"


def _app_js() -> str:
    return APP_JS.read_text(encoding="utf-8")


def test_show_launcher_defaults_focus_search_false() -> None:
    js = _app_js()
    assert "function showLauncher({ focusSearch = false } = {})" in js
    # 仅在显式要求时聚焦搜索框
    assert "if (focusSearch && el.launcherSearch) el.launcherSearch.focus();" in js
    # 不得再无条件 focus launcherSearch
    assert re.search(r"if\s*\(\s*el\.launcherSearch\s*\)\s*el\.launcherSearch\.focus\(\)", js) is None


def test_bootstrap_shows_launcher_without_stealing_focus_then_focuses_chat() -> None:
    js = _app_js()
    boot = js[js.index("async function bootstrap()") : js.index("async function refreshStatus()")]
    assert "showLauncher({ focusSearch: false })" in boot
    assert "el.chatInput.focus()" in boot
    # 启动路径不得传 focusSearch: true
    assert "showLauncher({ focusSearch: true })" not in boot


def test_new_tab_button_focuses_launcher_search() -> None:
    js = _app_js()
    assert 'showLauncher({ focusSearch: true })' in js
    assert "el.btnNewTab.addEventListener" in js


def test_bootstrap_failure_surfaces_error_near_composer() -> None:
    js = _app_js()
    # 启动失败时除 top-meta 外，还要在 composer 区域给出中文提示
    assert "el.composerHint.textContent = msg" in js
    assert "el.chatInput.placeholder = msg" in js
    # bootstrap().then(...).catch(...) 或 bootstrap().catch(...)
    idx = js.rfind("bootstrap()")
    assert idx >= 0
    catch = js[idx:]
    assert "启动失败" in catch
    assert "topMeta" in catch
    assert "composerHint" in catch
    assert ".catch(" in catch
