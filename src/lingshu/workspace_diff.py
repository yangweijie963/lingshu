"""工作区改动审阅：按文件列出 git 改动（含未跟踪新文件）。"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

from lingshu.procutil import windows_no_window_kwargs
from lingshu.textcodec import decode_text, decode_text_with_encoding, is_mostly_binary

_MAX_FILE_DIFF = 64_000
_MAX_FILES = 200
_MAX_UNTRACKED_BYTES = 256_000


def collect_workspace_diff(workdir: Path) -> dict[str, Any]:
    """返回 Codex 式审阅数据：files[{path,status,staged,diff}]。

    workdir 可以是仓库根或其子目录；改动按仓库根列出整个工作区。
    """
    start = Path(workdir).expanduser().resolve()
    payload: dict[str, Any] = {
        "workdir": str(start),
        "is_git": False,
        "files": [],
        "error": None,
    }
    repo_root = _git_toplevel(start)
    if repo_root is None:
        payload["error"] = "当前工作目录不是 git 仓库"
        return payload
    payload["is_git"] = True
    payload["git_root"] = str(repo_root)

    code, out, err = _run_git(repo_root, ["status", "--porcelain=v1", "-uall"])
    if code != 0:
        payload["error"] = (err or out or "git status 失败").strip()
        return payload

    entries: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw_line in (out or "").splitlines():
        if not raw_line.strip():
            continue
        entry = _parse_status_line(raw_line)
        if entry is None:
            continue
        path = entry["path"]
        if path in seen:
            continue
        seen.add(path)
        entries.append(entry)
        if len(entries) >= _MAX_FILES:
            break

    # 一次 git diff HEAD（必要时再一次 --cached），再按文件拆分，减少 Windows 弹窗次数
    head_map: dict[str, str] = {}
    cached_map: dict[str, str] = {}
    tracked = [e for e in entries if e["status"] != "untracked"]
    if tracked:
        _c, head_out, _e = _run_git(repo_root, ["diff", "HEAD"])
        head_map = _split_unified_diffs(head_out or "")
        missing = [e for e in tracked if e["path"] not in head_map or not head_map[e["path"]].strip()]
        if missing:
            _c2, cached_out, _e2 = _run_git(repo_root, ["diff", "--cached"])
            cached_map = _split_unified_diffs(cached_out or "")

    files: list[dict[str, Any]] = []
    for entry in entries:
        path = entry["path"]
        status = entry["status"]
        if status == "untracked":
            diff_text = _untracked_diff(repo_root, path)
        else:
            diff_text = head_map.get(path) or cached_map.get(path) or ""
            if diff_text.strip():
                diff_text = diff_text[:_MAX_FILE_DIFF]
            else:
                # 重命名/稀有状态等拆分失败时回退单文件调用
                diff_text = _file_diff(repo_root, path, status)
        files.append(
            {
                "path": path,
                "status": status,
                "staged": entry["staged"],
                "diff": diff_text,
            }
        )

    payload["files"] = files
    return payload


def _git_toplevel(start: Path) -> Path | None:
    """用 git rev-parse --show-toplevel 解析仓库根；不在任何仓库内则返回 None。"""
    code, out, _err = _run_git(start, ["rev-parse", "--show-toplevel"])
    if code != 0:
        return None
    top = (out or "").strip()
    if not top:
        return None
    try:
        return Path(top).resolve()
    except OSError:
        return None


def _parse_status_line(line: str) -> dict[str, Any] | None:
    # XY PATH 或 XY ORIG -> PATH（重命名）
    if len(line) < 4:
        return None
    x, y = line[0], line[1]
    rest = line[3:]
    if " -> " in rest:
        path = rest.split(" -> ", 1)[1].strip()
    else:
        path = rest.strip()
    if path.startswith('"') and path.endswith('"'):
        path = _unescape_git_path(path[1:-1])
    if not path:
        return None

    staged = x not in {" ", "?"}
    if x == "?" or y == "?":
        status = "untracked"
        staged = False
    elif x == "D" or y == "D":
        status = "deleted"
    elif x == "A" or y == "A":
        status = "added"
    elif x == "R" or y == "R":
        status = "renamed"
    elif x == "M" or y == "M":
        status = "modified"
    else:
        status = "modified"
    return {"path": path, "status": status, "staged": staged}


def _unescape_git_path(value: str) -> str:
    # git 对非 ASCII 路径可能用 C 风格转义
    try:
        return bytes(value, "utf-8").decode("unicode_escape").encode("latin1").decode("utf-8")
    except (UnicodeDecodeError, UnicodeEncodeError, ValueError):
        return value


def _path_from_diff_git_line(line: str) -> str | None:
    """从 ``diff --git a/… b/…`` 取出 b 侧路径。"""
    rest = line[len("diff --git ") :].rstrip("\r\n")
    marker = " b/"
    idx = rest.rfind(marker)
    if idx < 0:
        return None
    path = rest[idx + len(marker) :]
    if path.startswith('"') and path.endswith('"'):
        return _unescape_git_path(path[1:-1])
    return path


def _split_unified_diffs(text: str) -> dict[str, str]:
    """把多文件 unified diff 拆成 {相对路径: 该文件 diff 文本}。"""
    chunks: dict[str, str] = {}
    if not (text or "").strip():
        return chunks
    current: str | None = None
    buf: list[str] = []

    def flush() -> None:
        nonlocal current, buf
        if current is not None and buf:
            chunks[current] = "".join(buf)
        current = None
        buf = []

    for line in text.splitlines(keepends=True):
        if line.startswith("diff --git "):
            flush()
            current = _path_from_diff_git_line(line)
            buf = [line] if current is not None else []
            if current is None:
                buf = []
        elif current is not None:
            buf.append(line)
    flush()
    return chunks


def _file_diff(root: Path, rel: str, status: str) -> str:
    if status == "untracked":
        return _untracked_diff(root, rel)
    # 相对 HEAD：覆盖已暂存与未暂存的已跟踪改动
    code, out, err = _run_git(root, ["diff", "HEAD", "--", rel])
    text = out or ""
    if code != 0 and not text:
        text = err or ""
    if not text.strip() and status == "added":
        # 已暂存的新文件在部分状态下 diff HEAD 可能为空，再试 cached
        code2, out2, _ = _run_git(root, ["diff", "--cached", "--", rel])
        if code2 == 0 and out2:
            text = out2
    return (text or "")[:_MAX_FILE_DIFF]


def _untracked_diff(root: Path, rel: str) -> str:
    path = (root / rel).resolve()
    try:
        path.relative_to(root)
    except ValueError:
        return f"diff --git a/{rel} b/{rel}\n--- /dev/null\n+++ b/{rel}\n@@ 路径越界 @@\n"
    if not path.is_file():
        if path.is_dir():
            return f"diff --git a/{rel} b/{rel}\n--- /dev/null\n+++ b/{rel}\n@@ 未跟踪目录 @@\n"
        return ""
    try:
        size = path.stat().st_size
    except OSError as exc:
        return f"无法读取 {rel}: {exc}"
    if size > _MAX_UNTRACKED_BYTES:
        return (
            f"diff --git a/{rel} b/{rel}\n"
            f"--- /dev/null\n+++ b/{rel}\n"
            f"@@ 文件过大（{size} bytes），未展开内容 @@\n"
        )
    # 直接读文件合成 diff，避免 git --no-index 输出在 GBK locale 下被误解码；
    # 也避开 Windows 上 /dev/null 与编码相关的不稳定行为。
    return _synthetic_new_file_diff(rel, path)[:_MAX_FILE_DIFF]


def _synthetic_new_file_diff(rel: str, path: Path) -> str:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        return f"无法读取 {rel}: {exc}"
    if is_mostly_binary(raw):
        return (
            f"diff --git a/{rel} b/{rel}\n"
            f"new file mode 100644\n"
            f"--- /dev/null\n+++ b/{rel}\n"
            f"@@ 二进制文件（{len(raw)} bytes）@@\n"
        )
    text, _enc = decode_text_with_encoding(raw)
    lines = text.splitlines()
    body = "".join(f"+{line}\n" for line in lines)
    n = len(lines) if lines else 0
    header = (
        f"diff --git a/{rel} b/{rel}\n"
        f"new file mode 100644\n"
        f"--- /dev/null\n"
        f"+++ b/{rel}\n"
        f"@@ -0,0 +1,{n} @@\n"
        if n
        else (
            f"diff --git a/{rel} b/{rel}\n"
            f"new file mode 100644\n"
            f"--- /dev/null\n"
            f"+++ b/{rel}\n"
            f"@@ -0,0 +0,0 @@\n"
        )
    )
    return header + body


def _run_git(root: Path, argv: list[str], *, check: bool = True) -> tuple[int, str, str]:
    # 按字节捕获再解码：避免 text=True 在 GBK Windows 上把 UTF-8 diff 解成乱码
    try:
        completed = subprocess.run(
            ["git", "-c", "core.quotepath=false", *argv],
            cwd=str(root),
            capture_output=True,
            timeout=30,
            **windows_no_window_kwargs(),
        )
    except FileNotFoundError:
        return 127, "", "未找到 git 可执行文件"
    except subprocess.TimeoutExpired:
        return 124, "", "git 命令超时"
    return (
        completed.returncode,
        decode_text(completed.stdout or b""),
        decode_text(completed.stderr or b""),
    )
