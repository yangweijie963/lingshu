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
        # 允许直接给可执行路径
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
        # 交互式登录 shell，无额外窗口
        return path, [path, "--login", "-i"]
    if shell_id == "wsl":
        return path, [path]
    if shell_id == "powershell":
        return path, [path, "-NoLogo", "-NoExit"]
    if shell_id == "cmd":
        return path, [path]
    return path, [path]


def _which_win(names: list[str]) -> str | None:
    for name in names:
        p = shutil.which(name)
        if p:
            return p
        # 常见绝对路径兜底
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
        # 父进程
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
                    # 子进程是否退出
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
    """Windows ConPTY via pywinpty（无黑框）。"""

    def __init__(self, argv: list[str], cwd: Path, cols: int, rows: int, on_data: Callable[[bytes], None]) -> None:
        try:
            from winpty import PtyProcess  # type: ignore
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError("Windows 终端需要 pywinpty（pip install pywinpty）") from exc

        # PtyProcess.spawn 使用 ConPTY，不会弹黑色控制台窗口
        cmd = subprocess_list_to_cmdline(argv)
        self._proc = PtyProcess.spawn(
            cmd,
            cwd=str(cwd),
            dimensions=(rows, cols),
            env=_sanitized_env(),
        )
        self._on_data = on_data
        self._alive = True
        self._thread = threading.Thread(target=self._loop, name="lingshu-pty-win", daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        while self._alive:
            try:
                if not self._proc.isalive():
                    self._alive = False
                    break
                data = self._proc.read(8192)
                if not data:
                    time.sleep(0.02)
                    continue
                raw = data.encode("utf-8", errors="replace") if isinstance(data, str) else data
                self._on_data(raw)
            except EOFError:
                self._alive = False
                break
            except Exception:
                time.sleep(0.05)

    def write(self, data: bytes) -> None:
        try:
            text = data.decode("utf-8", errors="replace")
            self._proc.write(text)
        except Exception:
            pass

    def resize(self, cols: int, rows: int) -> None:
        try:
            self._proc.setwinsize(rows, cols)
        except Exception:
            pass

    def close(self) -> None:
        self._alive = False
        try:
            self._proc.terminate(force=True)
        except Exception:
            pass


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
            escaped = arg.replace('"', '\\"')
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
