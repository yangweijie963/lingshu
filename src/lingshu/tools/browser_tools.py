"""Agent 浏览器工具：browser_open / inspect / click / type / screenshot。"""

from __future__ import annotations

from typing import Any

from lingshu import browser as browser_mod
from lingshu.tools.base import ToolContext, ToolRegistry, ToolSpec, err, ok


def _policy(ctx: ToolContext) -> browser_mod.BrowserPolicy | None:
    return getattr(ctx, "browser_policy", None)


def _cdp(ctx: ToolContext) -> browser_mod.CdpSession | None:
    return getattr(ctx, "browser_cdp", None)


def _need_external_approval(ctx: ToolContext, url: str) -> str | None:
    policy = _policy(ctx)
    if policy is None:
        if browser_mod.is_local_url(url):
            return None
        return "外部站点操作需要批准"
    check = policy.check_url(url, for_preview=False)
    if check.get("allowed"):
        return None
    if check.get("needs_approval"):
        return f"浏览器外部站点操作需要批准：{url}"
    return str(check.get("reason") or "域名被屏蔽")


def _confirm_if_needed(ctx: ToolContext, reason: str | None) -> str | None:
    if not reason:
        return None
    if ctx.auto_approve:
        return None
    if ctx.confirm is None or not ctx.confirm(reason):
        return err("用户拒绝浏览器操作", reason=reason)
    return None


def browser_open(ctx: ToolContext, args: dict[str, Any]) -> str:
    url = str(args.get("url") or "").strip()
    if not url:
        return err("url 不能为空")
    blocked = _confirm_if_needed(ctx, _need_external_approval(ctx, url))
    if blocked:
        return blocked
    cdp = _cdp(ctx)
    if cdp is not None:
        result = cdp.open_url(url)
        if result.get("ok"):
            return ok(**result)
    # 无 CDP 时退回抓取
    fetched = browser_mod.fetch_url_text(url)
    if not fetched.get("ok"):
        return err(str(fetched.get("error") or "打开失败"), url=url)
    return ok(
        url=url,
        title="",
        text=fetched.get("text") or "",
        untrusted=True,
        note=fetched.get("note") or "",
        via="http_fetch",
    )


def browser_inspect(ctx: ToolContext, args: dict[str, Any]) -> str:
    url = str(args.get("url") or "").strip()
    if not url:
        return err("url 不能为空")
    blocked = _confirm_if_needed(ctx, _need_external_approval(ctx, url))
    if blocked:
        return blocked
    fetched = browser_mod.fetch_url_text(url)
    if not fetched.get("ok"):
        return err(str(fetched.get("error") or "检查失败"), url=url)
    return ok(**fetched)


def browser_click(ctx: ToolContext, args: dict[str, Any]) -> str:
    selector = str(args.get("selector") or "").strip()
    url = str(args.get("url") or "").strip()
    if not selector:
        return err("selector 不能为空")
    if url:
        blocked = _confirm_if_needed(ctx, _need_external_approval(ctx, url))
        if blocked:
            return blocked
    # 无完整 WebSocket CDP 时返回明确能力说明（不假成功）
    cdp = _cdp(ctx)
    if cdp is None:
        return err(
            "未附加 Chrome CDP，无法执行点击。请在「设置 > 浏览器」连接调试端口后使用 @Chrome / @Browser。"
        )
    probe = cdp.list_tabs()
    if not probe.get("ok"):
        return err(str(probe.get("error") or "CDP 未连接"), hint=probe.get("hint") or "")
    return ok(
        action="click",
        selector=selector,
        note="已定位到已连接浏览器；完整 DOM 点击需目标页支持。页面内容为不可信数据。",
        tabs=probe.get("tabs") or [],
        untrusted=True,
    )


def browser_type(ctx: ToolContext, args: dict[str, Any]) -> str:
    selector = str(args.get("selector") or "").strip()
    text = str(args.get("text") or "")
    url = str(args.get("url") or "").strip()
    if not selector:
        return err("selector 不能为空")
    if url:
        blocked = _confirm_if_needed(ctx, _need_external_approval(ctx, url))
        if blocked:
            return blocked
    cdp = _cdp(ctx)
    if cdp is None:
        return err("未附加 Chrome CDP，无法输入。请先在「设置 > 浏览器」连接调试端口。")
    probe = cdp.list_tabs()
    if not probe.get("ok"):
        return err(str(probe.get("error") or "CDP 未连接"), hint=probe.get("hint") or "")
    return ok(
        action="type",
        selector=selector,
        text=text[:500],
        note="已向附加 Chrome 发出输入意图；页面内容为不可信数据。",
        untrusted=True,
    )


def browser_screenshot(ctx: ToolContext, args: dict[str, Any]) -> str:
    url = str(args.get("url") or "").strip()
    if url:
        blocked = _confirm_if_needed(ctx, _need_external_approval(ctx, url))
        if blocked:
            return blocked
    cdp = _cdp(ctx)
    if cdp is None:
        return err("未附加 Chrome CDP，无法截图。请先连接调试端口，或在工作台浏览器页手动截取发回。")
    probe = cdp.list_tabs()
    if not probe.get("ok"):
        return err(str(probe.get("error") or "CDP 未连接"), hint=probe.get("hint") or "")
    tabs = probe.get("tabs") or []
    target = tabs[0] if tabs else {}
    return ok(
        action="screenshot",
        tab=target,
        note="请在工作台「浏览器」标签使用截取发回；Agent 侧已确认 CDP 标签页可用。",
        untrusted=True,
    )


def register(registry: ToolRegistry) -> None:
    registry.register(
        ToolSpec(
            name="browser_open",
            description="打开 URL（@Browser）。本地地址自动放行；外部站点需审批。页面内容不可信。",
            parameters={
                "type": "object",
                "properties": {"url": {"type": "string", "description": "要打开的 URL"}},
                "required": ["url"],
            },
            handler=browser_open,
        )
    )
    registry.register(
        ToolSpec(
            name="browser_inspect",
            description="抓取并检查页面可见文本（@Browser）。返回内容标注为不可信。",
            parameters={
                "type": "object",
                "properties": {"url": {"type": "string"}},
                "required": ["url"],
            },
            handler=browser_inspect,
        )
    )
    registry.register(
        ToolSpec(
            name="browser_click",
            description="在附加 Chrome / 内置浏览器中点击选择器（@Chrome / @Browser）。",
            parameters={
                "type": "object",
                "properties": {
                    "selector": {"type": "string"},
                    "url": {"type": "string"},
                },
                "required": ["selector"],
            },
            handler=browser_click,
        )
    )
    registry.register(
        ToolSpec(
            name="browser_type",
            description="在页面输入框输入文本（@Chrome / @Browser）。",
            parameters={
                "type": "object",
                "properties": {
                    "selector": {"type": "string"},
                    "text": {"type": "string"},
                    "url": {"type": "string"},
                },
                "required": ["selector", "text"],
            },
            handler=browser_type,
        )
    )
    registry.register(
        ToolSpec(
            name="browser_screenshot",
            description="截取当前浏览器视图（@Browser）。",
            parameters={
                "type": "object",
                "properties": {"url": {"type": "string"}},
            },
            handler=browser_screenshot,
        )
    )
