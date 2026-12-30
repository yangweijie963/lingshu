"""每会话独立持久 PTY 终端（Linux/macOS pty；Windows ConPTY/pywinpty）。

Windows 下严禁弹出黑色控制台窗口：使用 ConPTY / CREATE_NO_WINDOW。
"""

from __future__ import annotations

import os
import re
import select
import shutil
import signal
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from lingshu.procutil import windows_no_window_kwargs
from lingshu.redact import redact_text

_ANSI_RE = re.compile(r"\x1b(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~]|\][^\x07]*(?:\x07|\x1b\\))")
_DEFAULT_ROWS = 32
_DEFAULT_COLS = 120
_MAX_HISTORY_BYTES = 256_000
_MAX_READ_LINES = 500


def strip_ansi(text: str) -> str:
    return _ANSI_RE.sub("", text or "")


def normalize_windows_terminal_input(data: bytes) -> bytes:
    """ConPTY / Windows 终端把 Enter 视为 CR；把裸 LF 规范成 CR，保留已有 CRLF/CR。"""
    if not data or sys.platform != "win32":
        return data
    # 先统一 CRLF → CR，再把剩余 LF → CR
    text = data.decode("utf-8", errors="replace")
    text = text.replace("\r\n", "\r").replace("\n", "\r")
    return text.encode("utf-8", errors="replace")


def detect_shells() -> list[dict[str, str]]:
    """探测本机可用 shell（Windows 重点探测 PowerShell / cmd / Git Bash / WSL）。"""
    found: list[dict[str, str]] = []
    if sys.platform == "win32":
        candidates = [
            ("powershell", "PowerShell", _which_win(["pwsh.exe", "powershell.exe"])),
            ("cmd", "Command Prompt", _which_win(["cmd.exe"])),
            ("gitbash", "Git Bash", _find_git_bash()),
            ("wsl", "WSL", _which_win(["wsl.exe"])),
        ]
        for key, label, path in candidates:
            if path:
                found.append({"id": key, "label": label, "path": path})
    else:
        shell = os.environ.get("SHELL") or "/bin/bash"
        if Path(shell).exists():
            found.append({"id": "default", "label": Path(shell).name, "path": shell})
        for name in ("bash", "zsh", "fish", "sh"):
            p = shutil.which(name)
            if p and not any(x["path"] == p for x in found):
                found.append({"id": name, "label": name, "path": p})
    return found


def resolve_shell(preferred: str | None = None) -> tuple[str, list[str]]:
    """返回 (executable, argv)。"""
    shells = detect_shells()
    preferred = (preferred or "").strip().lower()
    if preferred:
        for item in shells:
            if item["id"] == preferred or item["path"].lower() == preferred.lower():
                return _shell_argv(item["id"], item["path"])
        if Path(preferred).exists() or shutil.which(preferred):
            path = preferred if Path(preferred).exists() else shutil.which(preferred) or preferred
            return path, [path]
    if shells:
        return _shell_argv(shells[0]["id"], shells[0]["path"])
    if sys.platform == "win32":
        cmd = _which_win(["cmd.exe"]) or "cmd.exe"
        return cmd, [cmd]
    shell = os.environ.get("SHELL") or "/bin/sh"
    return shell, [shell]


def _shell_argv(shell_id: str, path: str) -> tuple[str, list[str]]:
    if shell_id == "gitbash":
        return path, [path, "--login", "-i"]
    if shell_id == "wsl":
        return path, [path]
    if shell_id == "powershell":
        # -NoLogo 减少噪声；-NoExit 保持会话；-ExecutionPolicy Bypass 避免策略卡死
        return path, [path, "-NoLogo", "-NoExit", "-ExecutionPolicy", "Bypass"]
    if shell_id == "cmd":
        # /K 保持交互；/Q 关闭 echo 干扰较少，但保留默认提示符更直观
        return path, [path]
    return path, [path]


def _which_win(names: list[str]) -> str | None:
    for name in names:
        p = shutil.which(name)
        if p:
            return p
        for base in (
            os.environ.get("SystemRoot", r"C:\Windows"),
            os.environ.get("WINDIR", r"C:\Windows"),
            r"C:\Windows\System32",
            r"C:\Program Files\PowerShell\7",
            r"C:\Program Files\Git\bin",
            r"C:\Program Files\Git\usr\bin",
        ):
            cand = Path(base) / name
            if cand.is_file():
                return str(cand)
    return None


def _find_git_bash() -> str | None:
    for cand in (
        r"C:\Program Files\Git\bin\bash.exe",
        r"C:\Program Files\Git\usr\bin\bash.exe",
        r"C:\Program Files (x86)\Git\bin\bash.exe",
    ):
        if Path(cand).is_file():
            return cand
    return _which_win(["bash.exe"])


@dataclass
class PtySession:
    key: str
    cwd: Path
    shell_id: str
    cols: int = _DEFAULT_COLS
    rows: int = _DEFAULT_ROWS
    history: bytearray = field(default_factory=bytearray)
    alive: bool = False
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _subscribers: list[Callable[[bytes], None]] = field(default_factory=list)
    _impl: Any = None
    _reader: threading.Thread | None = None

    def subscribe(self, cb: Callable[[bytes], None]) -> None:
        with self._lock:
            self._subscribers.append(cb)

    def unsubscribe(self, cb: Callable[[bytes], None]) -> None:
        with self._lock:
            if cb in self._subscribers:
                self._subscribers.remove(cb)

    def _broadcast(self, data: bytes) -> None:
        if not data:
            return
        with self._lock:
            self.history.extend(data)
            if len(self.history) > _MAX_HISTORY_BYTES:
                self.history = self.history[-_MAX_HISTORY_BYTES:]
            subs = list(self._subscribers)
        for cb in subs:
            try:
                cb(data)
            except Exception:
                pass

    def write(self, data: bytes | str) -> None:
        raw = data.encode("utf-8", errors="replace") if isinstance(data, str) else data
        if not raw or not self.alive or self._impl is None:
            return
        if sys.platform == "win32":
            raw = normalize_windows_terminal_input(raw)
        self._impl.write(raw)

    def resize(self, cols: int, rows: int) -> None:
        self.cols = max(20, min(int(cols or self.cols), 500))
        self.rows = max(5, min(int(rows or self.rows), 200))
        if self.alive and self._impl is not None:
            self._impl.resize(self.cols, self.rows)

    def read_plain_lines(self, n: int = 80) -> str:
        n = max(1, min(int(n or 80), _MAX_READ_LINES))
        with self._lock:
            text = self.history.decode("utf-8", errors="replace")
        plain = strip_ansi(text)
        plain = redact_text(plain)
        lines = plain.splitlines()
        clipped = lines[-n:]
        out = "\n".join(clipped)
        if len(out) > 24_000:
            out = out[-24_000:]
        return out

    def close(self) -> None:
        self.alive = False
        impl = self._impl
        self._impl = None
        if impl is not None:
            try:
                impl.close()
            except Exception:
                pass
        # Windows：给 ConPTY/句柄释放一点时间，避免随后删目录失败
        if sys.platform == "win32":
            time.sleep(0.15)


class _UnixPty:
    def __init__(self, argv: list[str], cwd: Path, cols: int, rows: int, on_data: Callable[[bytes], None]) -> None:
        import pty as _pty
        import fcntl
        import termios
        import struct

        self._pty = _pty
        self.pid, self.fd = _pty.fork()
        if self.pid == 0:
            try:
                os.chdir(str(cwd))
            except OSError:
                pass
            os.environ.setdefault("TERM", "xterm-256color")
            os.execvp(argv[0], argv)
            os._exit(127)
        try:
            fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        except OSError:
            pass
        flags = fcntl.fcntl(self.fd, fcntl.F_GETFL)
        fcntl.fcntl(self.fd, fcntl.F_SETFL, flags | os.O_NONBLOCK)
        self._on_data = on_data
        self._alive = True
        self._thread = threading.Thread(target=self._loop, name="lingshu-pty-unix", daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        while self._alive:
            try:
                r, _, _ = select.select([self.fd], [], [], 0.25)
                if not r:
                    pid, _status = os.waitpid(self.pid, os.WNOHANG)
                    if pid != 0:
                        self._alive = False
                        break
                    continue
                data = os.read(self.fd, 8192)
                if not data:
                    self._alive = False
                    break
                self._on_data(data)
            except OSError:
                self._alive = False
                break

    def write(self, data: bytes) -> None:
        try:
            os.write(self.fd, data)
        except OSError:
            pass

    def resize(self, cols: int, rows: int) -> None:
        import fcntl
        import termios
        import struct

        try:
            fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        except OSError:
            pass

    def close(self) -> None:
        self._alive = False
        try:
            os.kill(self.pid, signal.SIGHUP)
        except OSError:
            pass
        try:
            os.close(self.fd)
        except OSError:
            pass


class _WinConPty:
    """Windows ConPTY via pywinpty（无黑框）。

    优先使用底层 ``winpty.PTY`` 非阻塞读；失败时回退 ``PtyProcess``。
    所有写入在上层已规范为 CR。
    """

    def __init__(self, argv: list[str], cwd: Path, cols: int, rows: int, on_data: Callable[[bytes], None]) -> None:
        self._on_data = on_data
        self._alive = True
        self._backend = ""
        self._pty = None
        self._proc = None
        env = _sanitized_env()
        cmdline = subprocess_list_to_cmdline(argv)
        cwd_s = str(cwd)
        last_err: Exception | None = None

        # 1) 底层 PTY（非阻塞读更适合 GUI / pythonw）
        try:
            from winpty import PTY  # type: ignore

            pty = PTY(cols, rows)
            # pywinpty: spawn(cmdline, cwd=...)；部分版本签名为位置参数
            try:
                spawned = pty.spawn(cmdline, cwd=cwd_s, env=env)
            except TypeError:
                try:
                    spawned = pty.spawn(cmdline, cwd=cwd_s)
                except TypeError:
                    spawned = pty.spawn(cmdline)
            if spawned is False:
                raise RuntimeError("winpty.PTY.spawn 返回 False")
            self._pty = pty
            self._backend = "pty"
        except Exception as exc:  # pragma: no cover - Windows only
            last_err = exc
            self._pty = None

        # 2) PtyProcess 回退
        if self._pty is None:
            try:
                from winpty import PtyProcess  # type: ignore

                try:
                    self._proc = PtyProcess.spawn(
                        cmdline,
                        cwd=cwd_s,
                        dimensions=(rows, cols),
                        env=env,
                    )
                except TypeError:
                    self._proc = PtyProcess.spawn(cmdline, cwd=cwd_s, dimensions=(rows, cols))
                self._backend = "ptyprocess"
            except Exception as exc:  # pragma: no cover
                last_err = exc
                raise RuntimeError(
                    "Windows 终端需要可用的 pywinpty/ConPTY："
                    f"{type(last_err).__name__}: {last_err}"
                ) from last_err

        self._thread = threading.Thread(target=self._loop, name="lingshu-pty-win", daemon=True)
        self._thread.start()
        # 给 shell 一点时间吐出初始提示符
        time.sleep(0.05)

    def _loop(self) -> None:
        idle = 0
        while self._alive:
            try:
                if self._backend == "pty" and self._pty is not None:
                    if hasattr(self._pty, "isalive") and not self._pty.isalive():
                        # 再尝试读尽残余
                        try:
                            leftover = self._read_pty(blocking=False)
                            if leftover:
                                self._emit(leftover)
                        except Exception:
                            pass
                        self._alive = False
                        break
                    data = self._read_pty(blocking=False)
                    if data:
                        idle = 0
                        self._emit(data)
                    else:
                        idle += 1
                        time.sleep(0.02 if idle < 50 else 0.05)
                    continue

                # PtyProcess 路径
                assert self._proc is not None
                if not self._proc.isalive():
                    self._alive = False
                    break
                try:
                    data = self._proc.read(4096)
                except EOFError:
                    self._alive = False
                    break
                if not data:
                    idle += 1
                    time.sleep(0.02 if idle < 50 else 0.05)
                    continue
                idle = 0
                self._emit(data)
            except EOFError:
                self._alive = False
                break
            except Exception:
                # 短暂异常不立刻杀死会话（ConPTY 偶发）
                time.sleep(0.05)

    def _read_pty(self, *, blocking: bool = False) -> str | bytes:
        assert self._pty is not None
        try:
            return self._pty.read(blocking=blocking)  # type: ignore[call-arg]
        except TypeError:
            try:
                return self._pty.read(4096, blocking=blocking)  # type: ignore[call-arg]
            except TypeError:
                return self._pty.read()  # type: ignore[call-arg]

    def _emit(self, data: str | bytes) -> None:
        if not data:
            return
        raw = data.encode("utf-8", errors="replace") if isinstance(data, str) else bytes(data)
        if raw:
            self._on_data(raw)

    def write(self, data: bytes) -> None:
        try:
            text = data.decode("utf-8", errors="replace")
            if self._backend == "pty" and self._pty is not None:
                # 底层 PTY.write 接受 str
                self._pty.write(text)
            elif self._proc is not None:
                self._proc.write(text)
        except Exception:
            pass

    def resize(self, cols: int, rows: int) -> None:
        try:
            if self._backend == "pty" and self._pty is not None and hasattr(self._pty, "set_size"):
                self._pty.set_size(cols, rows)
            elif self._proc is not None:
                self._proc.setwinsize(rows, cols)
        except Exception:
            pass

    def close(self) -> None:
        self._alive = False
        try:
            if self._proc is not None:
                try:
                    self._proc.terminate(force=True)
                except Exception:
                    pass
            if self._pty is not None:
                # 尽量发送 Ctrl+C / exit；再丢弃引用让 GC/析构关句柄
                try:
                    self._pty.write("\x03")
                except Exception:
                    pass
                try:
                    if hasattr(self._pty, "cancel"):
                        self._pty.cancel()
                except Exception:
                    pass
        finally:
            self._proc = None
            self._pty = None
            if sys.platform == "win32":
                time.sleep(0.2)


def subprocess_list_to_cmdline(argv: list[str]) -> str:
    """Windows CreateProcess 命令行转义。"""
    if sys.platform != "win32":
        return " ".join(argv)
    parts: list[str] = []
    for arg in argv:
        if not arg:
            parts.append('""')
            continue
        if any(c in arg for c in ' \t"'):
            escaped = arg.replace('\\', '\\\\').replace('"', '\\"')
            parts.append(f'"{escaped}"')
        else:
            parts.append(arg)
    return " ".join(parts)


def _sanitized_env() -> dict[str, str]:
    drop = {
        "LINGSHU_API_KEY",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "AZURE_OPENAI_API_KEY",
    }
    env = {k: v for k, v in os.environ.items() if k not in drop}
    env.setdefault("TERM", "xterm-256color")
    env.setdefault("COLORTERM", "truecolor")
    # 避免 Python REPL 块缓冲导致“无输出”
    env.setdefault("PYTHONUNBUFFERED", "1")
    env.setdefault("PYTHONIOENCODING", "utf-8")
    # ConPTY 下关闭一些会干扰的虚拟终端探测
    env.pop("TERM_PROGRAM", None)
    return env


class TerminalManager:
    """按会话 key 管理持久 PTY。"""

    def __init__(self) -> None:
        self._sessions: dict[str, PtySession] = {}
        self._lock = threading.Lock()
        self.default_shell: str = ""

    def get_or_create(
        self,
        key: str,
        cwd: Path,
        *,
        shell: str | None = None,
        cols: int = _DEFAULT_COLS,
        rows: int = _DEFAULT_ROWS,
    ) -> PtySession:
        key = str(key)
        with self._lock:
            existing = self._sessions.get(key)
            if existing is not None and existing.alive:
                return existing
            if existing is not None:
                existing.close()
            preferred = shell or self.default_shell
            shell_path, argv = resolve_shell(preferred)
            session = PtySession(
                key=key,
                cwd=Path(cwd).expanduser().resolve(),
                shell_id=preferred or Path(shell_path).stem,
                cols=cols,
                rows=rows,
            )
            session.alive = True

            def on_data(data: bytes) -> None:
                session._broadcast(data)

            if sys.platform == "win32":
                session._impl = _WinConPty(argv, session.cwd, cols, rows, on_data)
            else:
                session._impl = _UnixPty(argv, session.cwd, cols, rows, on_data)
            self._sessions[key] = session
            return session

    def get(self, key: str) -> PtySession | None:
        with self._lock:
            return self._sessions.get(key)

    def close(self, key: str) -> None:
        with self._lock:
            session = self._sessions.pop(key, None)
        if session is not None:
            session.close()

    def close_all(self) -> None:
        with self._lock:
            items = list(self._sessions.values())
            self._sessions.clear()
        for s in items:
            s.close()


# 模块级单例，供 Hub / 工具共用
terminal_manager = TerminalManager()


def windows_hidden_popen_kwargs() -> dict[str, Any]:
    """给非 PTY 的子进程（git worktree / MCP STDIO）用的无窗口参数。"""
    return windows_no_window_kwargs()
