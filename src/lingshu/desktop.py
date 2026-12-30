"""Windows 电脑端桌面 App：启动同伴服务并打开独立图形窗口。"""

from __future__ import annotations

import os
import socket
import sys
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from lingshu.hub import local_ipv4

if TYPE_CHECKING:
    from lingshu.hub import LingshuHub

# 保留 Win32 HICON 句柄，避免被 GC 后任务栏图标回退
_ICON_HANDLE_KEEPALIVE: list[Any] = []

APP_USER_MODEL_ID = "Lingshu.Desktop"
_WINDOW_TITLE = "灵枢"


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


def _resolve_desktop_icon_path() -> Path | None:
    """按优先级解析存在的 ``lingshu.ico``。

    1. ``LINGSHU_ICON_PATH``
    2. ``cwd/lingshu.ico``（用户安装目录常见）
    3. 包内 / 冻结包 ``desktop_ui/lingshu.ico``（``get_desktop_icon_path()``）
    4. 非冻结时仓库根目录 ``lingshu.ico``
    """
    from lingshu.resources import get_desktop_icon_path, is_frozen

    candidates: list[Path] = []
    env = (os.environ.get("LINGSHU_ICON_PATH") or "").strip()
    if env:
        candidates.append(Path(env).expanduser())
    candidates.append(Path.cwd() / "lingshu.ico")
    candidates.append(get_desktop_icon_path())
    if not is_frozen():
        # src/lingshu/desktop.py → parents[2] == 仓库根
        candidates.append(Path(__file__).resolve().parents[2] / "lingshu.ico")

    seen: set[str] = set()
    for path in candidates:
        try:
            resolved = path.expanduser().resolve()
        except OSError:
            continue
        key = str(resolved).lower()
        if key in seen:
            continue
        seen.add(key)
        if resolved.is_file():
            return resolved
    return None


def _set_windows_app_user_model_id(app_id: str = APP_USER_MODEL_ID) -> bool:
    """设置独立 AppUserModelID，避免任务栏归类到 pythonw.exe。"""
    if sys.platform != "win32":
        return False
    try:
        import ctypes

        shell32 = ctypes.windll.shell32  # type: ignore[attr-defined]
        shell32.SetCurrentProcessExplicitAppUserModelID.argtypes = [ctypes.c_wchar_p]
        shell32.SetCurrentProcessExplicitAppUserModelID.restype = ctypes.HRESULT
        hr = shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
        return int(hr) == 0
    except Exception:
        return False


def _configure_win32_pointer_apis() -> Any:
    """配置 user32 关键 API 的 64 位安全 ctypes 签名。"""
    import ctypes

    user32 = ctypes.windll.user32  # type: ignore[attr-defined]
    HWND = ctypes.c_void_p
    HANDLE = ctypes.c_void_p
    WPARAM = ctypes.c_size_t
    LPARAM = ctypes.c_ssize_t
    LONG_PTR = ctypes.c_ssize_t
    BOOL = ctypes.c_int
    UINT = ctypes.c_uint
    INT = ctypes.c_int

    user32.LoadImageW.argtypes = [
        HANDLE,
        ctypes.c_wchar_p,
        UINT,
        INT,
        INT,
        UINT,
    ]
    user32.LoadImageW.restype = HANDLE

    # 非阻塞投递图标消息（阻塞式同步消息会与 WinForms 消息循环 + GIL 死锁）
    user32.PostMessageW.argtypes = [HWND, UINT, WPARAM, LPARAM]
    user32.PostMessageW.restype = BOOL

    # SetClassLongPtrW：64 位必须用 Ptr 版本，避免句柄截断
    if hasattr(user32, "SetClassLongPtrW"):
        user32.SetClassLongPtrW.argtypes = [HWND, INT, LONG_PTR]
        user32.SetClassLongPtrW.restype = LONG_PTR
    else:
        user32.SetClassLongW.argtypes = [HWND, INT, ctypes.c_long]
        user32.SetClassLongW.restype = ctypes.c_long

    user32.GetSystemMetrics.argtypes = [INT]
    user32.GetSystemMetrics.restype = INT

    user32.IsWindowVisible.argtypes = [HWND]
    user32.IsWindowVisible.restype = BOOL

    user32.GetWindow.argtypes = [HWND, UINT]
    user32.GetWindow.restype = HWND

    user32.GetWindowTextW.argtypes = [HWND, ctypes.c_wchar_p, INT]
    user32.GetWindowTextW.restype = INT

    user32.GetWindowTextLengthW.argtypes = [HWND]
    user32.GetWindowTextLengthW.restype = INT

    user32.GetWindowThreadProcessId.argtypes = [HWND, ctypes.POINTER(ctypes.c_ulong)]
    user32.GetWindowThreadProcessId.restype = ctypes.c_ulong

    user32.EnumWindows.argtypes = [ctypes.WINFUNCTYPE(BOOL, HWND, LPARAM), LPARAM]
    user32.EnumWindows.restype = BOOL

    return user32


def _window_title(user32: Any, hwnd: Any) -> str:
    import ctypes

    try:
        n = int(user32.GetWindowTextLengthW(hwnd) or 0)
        if n <= 0:
            return ""
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        return buf.value or ""
    except Exception:
        return ""


def _find_current_process_hwnd(
    *,
    pid: int | None = None,
    title: str = _WINDOW_TITLE,
) -> int | None:
    """查找当前进程窗口 HWND：优先可见顶层窗，其次标题匹配「灵枢」。"""
    if sys.platform != "win32":
        return None
    try:
        import ctypes

        user32 = _configure_win32_pointer_apis()
        target_pid = int(pid if pid is not None else os.getpid())
        visible: list[int] = []
        by_title: list[int] = []
        GW_OWNER = 4

        @ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_ssize_t)
        def _enum(hwnd, _lparam):  # noqa: ANN001
            proc = ctypes.c_ulong(0)
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(proc))
            if int(proc.value) != target_pid:
                return 1
            owner = user32.GetWindow(hwnd, GW_OWNER)
            if owner:
                return 1
            hwnd_i = int(hwnd)
            if user32.IsWindowVisible(hwnd):
                visible.append(hwnd_i)
            if title and title in _window_title(user32, hwnd):
                by_title.append(hwnd_i)
            return 1

        user32.EnumWindows(_enum, 0)
        if visible:
            return visible[0]
        if by_title:
            return by_title[0]
        return None
    except Exception:
        return None


def _load_icon_handle(user32: Any, ico_path: Path, width: int, height: int) -> Any:
    IMAGE_ICON = 1
    LR_LOADFROMFILE = 0x0010
    return user32.LoadImageW(
        None,
        str(ico_path),
        IMAGE_ICON,
        int(width),
        int(height),
        LR_LOADFROMFILE,
    )


def _handle_as_int(handle: Any) -> int:
    """把 ctypes HANDLE / int 统一成整数指针值。"""
    if handle is None:
        return 0
    if isinstance(handle, int):
        return handle
    try:
        import ctypes

        return int(ctypes.cast(handle, ctypes.c_void_p).value or 0)
    except Exception:
        try:
            return int(handle)
        except Exception:
            return 0


def _apply_hwnd_icons(hwnd: int, ico_path: Path, *, keep: list[Any] | None = None) -> bool:
    """非阻塞设置窗口图标：SetClassLongPtrW + PostMessageW(WM_SETICON)。"""
    if sys.platform != "win32" or not hwnd:
        return False
    path = Path(ico_path)
    if not path.is_file():
        return False
    try:
        import ctypes

        user32 = _configure_win32_pointer_apis()
        SM_CXICON, SM_CYICON = 11, 12
        SM_CXSMICON, SM_CYSMICON = 49, 50
        WM_SETICON = 0x0080
        ICON_SMALL, ICON_BIG = 0, 1
        GCLP_HICON, GCLP_HICONSM = -14, -34

        cx = int(user32.GetSystemMetrics(SM_CXICON) or 32)
        cy = int(user32.GetSystemMetrics(SM_CYICON) or 32)
        cx_sm = int(user32.GetSystemMetrics(SM_CXSMICON) or 16)
        cy_sm = int(user32.GetSystemMetrics(SM_CYSMICON) or 16)

        h_big = _load_icon_handle(user32, path, cx, cy)
        h_small = _load_icon_handle(user32, path, cx_sm, cy_sm)
        big_i = _handle_as_int(h_big)
        small_i = _handle_as_int(h_small)
        if not big_i and not small_i:
            return False

        bucket = keep if keep is not None else _ICON_HANDLE_KEEPALIVE
        hwnd_p = ctypes.c_void_p(int(hwnd))

        set_ptr = getattr(user32, "SetClassLongPtrW", None)
        if set_ptr is not None:
            if big_i:
                bucket.append(h_big)
                set_ptr(hwnd_p, GCLP_HICON, big_i)
            if small_i:
                bucket.append(h_small)
                set_ptr(hwnd_p, GCLP_HICONSM, small_i)
        else:
            if big_i:
                bucket.append(h_big)
                user32.SetClassLongW(hwnd_p, GCLP_HICON, big_i)
            if small_i:
                bucket.append(h_small)
                user32.SetClassLongW(hwnd_p, GCLP_HICONSM, small_i)

        # 仅 PostMessageW：不阻塞消息循环，避免与 WinForms + GIL 死锁
        if big_i:
            user32.PostMessageW(hwnd_p, WM_SETICON, ICON_BIG, big_i)
        if small_i:
            user32.PostMessageW(hwnd_p, WM_SETICON, ICON_SMALL, small_i)
        return True
    except Exception:
        return False


def apply_windows_desktop_icon(
    ico_path: Path | None = None,
    *,
    hwnd: int | None = None,
    keep: list[Any] | None = None,
) -> bool:
    """对当前桌面窗口应用图标；非 Windows / 无图标时安全降级为 False。

    只走纯 Win32（PostMessageW / SetClassLongPtrW），绝不触碰 CLR/WinForms。
    """
    if sys.platform != "win32":
        return False
    path = Path(ico_path) if ico_path is not None else _resolve_desktop_icon_path()
    if path is None or not path.is_file():
        return False
    target = hwnd if hwnd is not None else _find_current_process_hwnd()
    if not target:
        return False
    return _apply_hwnd_icons(int(target), path, keep=keep)


def _schedule_icon_apply(ico_path: Path) -> None:
    """在 shown 回调里启动轻量 daemon：查找 HWND 并非阻塞设图标（只跑一次）。"""

    def _worker() -> None:
        # 给窗口 HWND 一点出现时间；全程不碰 UI 线程阻塞 API
        for _ in range(30):
            if apply_windows_desktop_icon(ico_path, keep=_ICON_HANDLE_KEEPALIVE):
                return
            time.sleep(0.05)

    threading.Thread(target=_worker, name="lingshu-icon", daemon=True).start()


class DesktopBridge:
    """暴露给前端的原生桥接：仅文件/文件夹选择与窗口控制，绝不提供任意路径读取。"""

    _MAX_PICK_BYTES = 10 * 1024 * 1024

    def __init__(self, ui_url: str | None = None) -> None:
        self._window: Any = None
        self._ui_url = (ui_url or "").strip() or None

    def bind_window(self, window: Any) -> None:
        self._window = window

    def set_ui_url(self, ui_url: str) -> None:
        self._ui_url = (ui_url or "").strip() or None

    def pick_files(self) -> dict[str, Any]:
        """打开原生多选文件对话框，返回 ``{files, folders, skipped}``。

        每个文件：``{name, size, mime, data_b64}``。超过 10MB 的进入 skipped。
        若平台允许选中目录，路径会出现在 ``folders``（供注册为项目文件夹）。
        """
        import base64
        import mimetypes

        window = self._window
        if window is None:
            return {"error": "窗口未就绪", "files": [], "folders": [], "skipped": []}

        try:
            import webview  # type: ignore
        except ImportError:
            return {"error": "未安装 pywebview", "files": [], "folders": [], "skipped": []}

        dialog = getattr(webview, "FileDialog", None)
        if dialog is not None:
            dialog_type = getattr(dialog, "OPEN", None)
        else:
            dialog_type = getattr(webview, "OPEN_DIALOG", None)
        if dialog_type is None:
            return {"error": "当前 pywebview 不支持文件对话框", "files": [], "folders": [], "skipped": []}

        try:
            result = window.create_file_dialog(dialog_type, allow_multiple=True)
        except TypeError:
            # 部分版本用 file_types 位置参数签名不同
            result = window.create_file_dialog(dialog_type, True)
        except Exception as exc:
            return {"error": str(exc), "files": [], "folders": [], "skipped": []}

        if not result:
            return {"files": [], "folders": [], "skipped": []}

        paths = result if isinstance(result, (list, tuple)) else [result]
        files: list[dict[str, Any]] = []
        folders: list[str] = []
        skipped: list[dict[str, Any]] = []
        for raw in paths:
            path = Path(str(raw))
            if path.is_dir():
                folders.append(str(path.resolve()))
                continue
            if not path.is_file():
                skipped.append({"name": path.name, "reason": "不是文件"})
                continue
            try:
                size = path.stat().st_size
            except OSError as exc:
                skipped.append({"name": path.name, "reason": str(exc)})
                continue
            if size > self._MAX_PICK_BYTES:
                skipped.append(
                    {
                        "name": path.name,
                        "size": size,
                        "reason": f"超过 {self._MAX_PICK_BYTES // (1024 * 1024)} MB 上限",
                    }
                )
                continue
            try:
                data = path.read_bytes()
            except OSError as exc:
                skipped.append({"name": path.name, "reason": str(exc)})
                continue
            mime, _ = mimetypes.guess_type(path.name)
            files.append(
                {
                    "name": path.name,
                    "size": len(data),
                    "mime": mime or "application/octet-stream",
                    "data_b64": base64.b64encode(data).decode("ascii"),
                }
            )
        return {"files": files, "folders": folders, "skipped": skipped}

    def pick_folder(self) -> str | None:
        """打开原生文件夹对话框，返回选中路径或 ``None``。"""
        window = self._window
        if window is None:
            return None
        try:
            import webview  # type: ignore
        except ImportError:
            return None

        dialog = getattr(webview, "FileDialog", None)
        if dialog is not None:
            dialog_type = getattr(dialog, "FOLDER", None)
        else:
            dialog_type = getattr(webview, "FOLDER_DIALOG", None)
        if dialog_type is None:
            return None

        try:
            result = window.create_file_dialog(dialog_type)
        except Exception:
            return None
        if not result:
            return None
        if isinstance(result, (list, tuple)):
            return str(result[0]) if result else None
        return str(result)

    def minimize_window(self) -> bool:
        """最小化原生窗口。"""
        window = self._window
        if window is None:
            return False
        try:
            window.minimize()
            return True
        except Exception:
            return False

    def close_window(self) -> bool:
        """关闭原生窗口。"""
        window = self._window
        if window is None:
            return False
        try:
            window.destroy()
            return True
        except Exception:
            try:
                window.hide()
                return True
            except Exception:
                return False

    def new_window(self) -> dict[str, Any]:
        """再开一个原生灵枢窗口（同一本地服务 / UI URL）。

        pywebview 在 ``start()`` 之后允许再调用 ``create_window``；须在 GUI 线程执行，
        桥接方法由 pywebview 在 GUI 线程回调，因此可安全调用。
        """
        url = self._ui_url
        if not url:
            return {"ok": False, "error": "窗口地址未知，无法新建窗口"}
        try:
            import webview  # type: ignore
        except ImportError:
            return {"ok": False, "error": "未安装 pywebview"}
        try:
            child = DesktopBridge(ui_url=url)
            window = webview.create_window(
                _WINDOW_TITLE,
                url,
                width=1280,
                height=800,
                js_api=child,
            )
            child.bind_window(window)
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc) or "新建窗口失败"}


def open_desktop_window(url: str, *, js_api: Any | None = None) -> str:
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

    # Windows：创建窗口前设置独立 AppUserModelID，避免任务栏显示 pythonw 图标
    _set_windows_app_user_model_id()
    ico_path = _resolve_desktop_icon_path()

    bridge = js_api if js_api is not None else DesktopBridge(ui_url=url)
    if isinstance(bridge, DesktopBridge):
        bridge.set_ui_url(url)
    window = webview.create_window(
        _WINDOW_TITLE,
        url,
        width=1280,
        height=800,
        js_api=bridge,
    )
    if isinstance(bridge, DesktopBridge):
        bridge.bind_window(window)

    if ico_path is not None and sys.platform == "win32":
        applied = {"done": False}

        def _on_shown() -> None:
            if applied["done"]:
                return
            applied["done"] = True
            _schedule_icon_apply(ico_path)

        try:
            window.events.shown += _on_shown
        except Exception:
            pass

    # 与历史行为一致：干净的 webview.start()，禁止 start(func=...) 跨线程写 UI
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
    from lingshu.ssl_trust import configure_system_truststore

    # 让 HTTPS（含企业代理根 CA）走操作系统信任库；失败则静默回退默认校验
    configure_system_truststore()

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
