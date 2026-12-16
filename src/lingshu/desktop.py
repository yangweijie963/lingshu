"""Windows 电脑端桌面 App：启动同伴服务并打开独立图形窗口。"""

from __future__ import annotations

import socket
import sys
import threading
import time
from typing import TYPE_CHECKING, Any

from lingshu.hub import local_ipv4

if TYPE_CHECKING:
    from lingshu.hub import LingshuHub


class DesktopWindowError(RuntimeError):
    """无法打开原生桌面窗口（例如未安装 pywebview）。"""


def _notify_error(message: str) -> None:
    """无控制台启动时尽量弹出系统提示；否则写到 stderr。"""
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(0, message, "灵枢", 0x10)  # type: ignore[attr-defined]
            return
        except Exception:
            pass
    print(message, file=sys.stderr)


def _wait_http_ready(port: int, *, timeout: float = 5.0) -> None:
    """等本地服务端口可连接，避免窗口首屏空白。"""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return
        except OSError:
            time.sleep(0.05)
    raise TimeoutError(f"本地服务未在 {timeout:.1f}s 内就绪（端口 {port}）")


def open_desktop_window(url: str) -> str:
    """在当前线程（必须是主线程）打开原生窗口，阻塞直到用户关闭窗口。

    返回后端名称 ``webview``。未安装 pywebview 时抛出 ``DesktopWindowError``，
    不会回退到系统浏览器（电脑端交付物是独立应用窗口）。
    """
    try:
        import webview  # type: ignore
    except ImportError as exc:
        raise DesktopWindowError(
            "未安装桌面窗口依赖 pywebview。请执行：pip install -e \".[desktop]\""
        ) from exc

    if threading.current_thread() is not threading.main_thread():
        raise DesktopWindowError(
            "pywebview 必须在主线程运行；请勿在后台线程调用 open_desktop_window。"
        )

    webview.create_window("灵枢", url, width=1280, height=800)
    webview.start()
    return "webview"


def run_desktop(
    hub: "LingshuHub",
    *,
    host: str = "0.0.0.0",
    port: int = 17820,
    open_ui: bool = True,
) -> None:
    """启动同伴 HTTP，并在主线程打开桌面窗口（关闭窗口即停止服务）。"""
    from lingshu.serve import create_server

    httpd = create_server(hub, host=host, port=port)
    actual_port = httpd.server_address[1]
    httpd.listen_port = actual_port
    display = local_ipv4() if host in {"0.0.0.0", "::"} else host
    ui_url = f"http://127.0.0.1:{actual_port}/app/"
    model_label = hub.settings.model
    if hub.mock:
        model_label = f"{model_label}（mock）"

    def _log(line: str) -> None:
        # pythonw / 无控制台启动时 stdout 可能不可用，忽略即可
        try:
            print(line)
        except Exception:
            pass

    _log("灵枢电脑端已启动")
    _log(f"  界面地址    {ui_url}")
    _log(f"  局域网地址  {display}:{actual_port}")
    _log(f"  邀请码      {hub.invite}")
    _log(f"  工作目录    {hub.settings.workdir}")
    _log(f"  模型        {model_label}")
    _log("手机可扫界面「手机遥控」中的二维码配对；USB 时另开窗口运行 lingshu phone-link。")

    server_thread = threading.Thread(
        target=httpd.serve_forever,
        name="lingshu-http",
        daemon=True,
    )
    server_thread.start()

    try:
        _wait_http_ready(actual_port)
        if open_ui:
            _log("  窗口后端    webview")
            open_desktop_window(ui_url)
            _log("窗口已关闭，正在停止本地服务…")
        else:
            _log("已按 --no-open 跳过窗口；按 Ctrl+C 停止。")
            try:
                while server_thread.is_alive():
                    server_thread.join(timeout=0.5)
            except KeyboardInterrupt:
                _log("\n已停止电脑端。")
    except DesktopWindowError as exc:
        _notify_error(str(exc))
        raise SystemExit(1) from exc
    except Exception as exc:
        _notify_error(f"电脑端启动失败：{exc}")
        raise
    finally:
        _shutdown_server(httpd)


def _shutdown_server(httpd: Any) -> None:
    try:
        httpd.shutdown()
    except Exception:
        pass
    try:
        httpd.server_close()
    except Exception:
        pass


def main() -> None:
    """gui-scripts 入口：无控制台窗口，等价于 ``lingshu desktop``。"""
    # 转给 CLI 子命令，保留 -w / --mock 等参数
    argv_rest = sys.argv[1:]
    sys.argv = [sys.argv[0], "desktop", *argv_rest]
    from lingshu.cli import main as cli_main

    cli_main()
