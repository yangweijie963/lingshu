"""桌面端配对二维码：白底静区 + 尺寸不被 .qrbox 裁切。"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_CSS = ROOT / "src" / "lingshu" / "desktop_ui" / "app.css"
APP_JS = ROOT / "src" / "lingshu" / "desktop_ui" / "app.js"


def _css_block(css: str, selector: str) -> str:
    m = re.search(rf"{re.escape(selector)}\s*\{{([^}}]+)\}}", css)
    assert m, f"missing CSS rule {selector}"
    return m.group(1)


def test_qrbox_has_white_quiet_zone_and_fits_qr() -> None:
    css = APP_CSS.read_text(encoding="utf-8")
    js = APP_JS.read_text(encoding="utf-8")

    grid = _css_block(css, ".conn-grid")
    assert "200px" in grid, "conn-grid first column should be 200px for qrbox"

    box = _css_block(css, ".qrbox")
    assert "200px" in box
    assert "padding: 16px" in box or "padding:16px" in box.replace(" ", "")
    assert "box-sizing: border-box" in box.replace(" ", "") or "box-sizing:border-box" in box.replace(" ", "")
    assert "#ffffff" in box.lower() or "#fff" in box.lower() or "background: #fff" in box

    # 内容区 = 200 - 16*2 = 168；QR 必须 ≤ 内容区
    assert re.search(r"width:\s*168\s*,", js) or re.search(r"width:\s*168\b", js)
    assert re.search(r"height:\s*168\s*,", js) or re.search(r"height:\s*168\b", js)
    assert "colorDark" in js and "#000000" in js
    assert "colorLight" in js and "#ffffff" in js
    assert "CorrectLevel.M" in js

    # 禁止旧的裁切尺寸
    assert not re.search(r"width:\s*164\s*,", js)
    assert "160px" not in _css_block(css, ".qrbox") or "padding" in box

    # canvas/img 不被圆角裁切模块
    assert ".qrbox canvas" in css or ".qrbox img" in css
    img_rule = css[css.find(".qrbox canvas") :]
    assert "border-radius: 0" in img_rule or "border-radius:0" in img_rule.replace(" ", "")
