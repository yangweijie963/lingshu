"""工作区文件浏览 / 搜索 / 读取（防路径穿越）。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from lingshu.textcodec import decode_text_with_encoding, is_mostly_binary

_IGNORE_NAMES = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".lingshu",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "dist",
    "build",
}
_MAX_LIST = 200
_MAX_FILE_BYTES = 256_000


def resolve_under(workdir: Path, rel: str | None = None) -> Path:
    """将相对路径解析到 workdir 内；空路径返回 workdir 本身。"""
    root = Path(workdir).expanduser().resolve()
    raw = (rel or "").strip().replace("\\", "/")
    if not raw or raw in {".", "./"}:
        return root
    if raw.startswith("/") or raw.startswith("~") or (len(raw) >= 2 and raw[1] == ":"):
        # 拒绝绝对路径；统一要求相对路径
        raise ValueError("path 必须是工作区内的相对路径")
    if ".." in Path(raw).parts:
        raise ValueError("路径越出工作目录")
    candidate = (root / raw).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise ValueError("路径越出工作目录") from exc
    return candidate


def list_workspace(
    workdir: Path,
    *,
    path: str = "",
    q: str = "",
    limit: int = _MAX_LIST,
) -> dict[str, Any]:
    root = Path(workdir).expanduser().resolve()
    query = (q or "").strip().lower()
    limit = max(1, min(int(limit or _MAX_LIST), _MAX_LIST))

    if query:
        return _search(root, query=query, limit=limit)

    target = resolve_under(root, path)
    if not target.exists():
        raise FileNotFoundError(f"路径不存在：{path or '.'}")
    if not target.is_dir():
        raise ValueError("path 必须是目录")

    entries: list[dict[str, Any]] = []
    try:
        children = sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
    except OSError as exc:
        raise ValueError(f"无法读取目录：{exc}") from exc

    for child in children:
        if child.name in _IGNORE_NAMES or child.name.startswith("."):
            # 仍展示点文件？规范说忽略 .git 等；隐藏普通 dotfiles 更清爽，但搜索时包含常见源文件
            if child.name in _IGNORE_NAMES:
                continue
            if child.name.startswith(".") and child.name not in {".env.example"}:
                continue
        try:
            rel = str(child.relative_to(root)).replace("\\", "/")
            st = child.stat()
        except OSError:
            continue
        entries.append(
            {
                "name": child.name,
                "path": rel,
                "type": "dir" if child.is_dir() else "file",
                "size": 0 if child.is_dir() else int(st.st_size),
            }
        )
        if len(entries) >= limit:
            break

    rel_dir = "" if target == root else str(target.relative_to(root)).replace("\\", "/")
    return {
        "workdir": str(root),
        "path": rel_dir,
        "entries": entries,
        "query": None,
    }


def _search(root: Path, *, query: str, limit: int) -> dict[str, Any]:
    hits: list[dict[str, Any]] = []
    for dirpath, dirnames, filenames in _walk(root):
        # 原地过滤忽略目录
        dirnames[:] = [d for d in dirnames if d not in _IGNORE_NAMES and not d.startswith(".")]
        base = Path(dirpath)
        for name in filenames:
            if name in _IGNORE_NAMES:
                continue
            full = base / name
            try:
                rel = str(full.relative_to(root)).replace("\\", "/")
            except ValueError:
                continue
            if query not in name.lower() and query not in rel.lower():
                continue
            try:
                size = int(full.stat().st_size)
            except OSError:
                size = 0
            hits.append({"name": name, "path": rel, "type": "file", "size": size})
            if len(hits) >= limit:
                return {"workdir": str(root), "path": "", "entries": hits, "query": query}
    return {"workdir": str(root), "path": "", "entries": hits, "query": query}


def _walk(root: Path):
    import os

    yield from os.walk(root)


def read_workspace_file(workdir: Path, path: str) -> dict[str, Any]:
    root = Path(workdir).expanduser().resolve()
    target = resolve_under(root, path)
    if not target.exists() or not target.is_file():
        raise FileNotFoundError(f"文件不存在：{path}")
    try:
        size = target.stat().st_size
    except OSError as exc:
        raise ValueError(f"无法读取文件：{exc}") from exc
    if size > _MAX_FILE_BYTES:
        raise ValueError(f"文件过大（>{_MAX_FILE_BYTES} 字节）")
    raw = target.read_bytes()
    if is_mostly_binary(raw):
        raise ValueError("文件看起来像二进制，无法作为文本读取")
    text, encoding = decode_text_with_encoding(raw)
    rel = str(target.relative_to(root)).replace("\\", "/")
    return {
        "path": rel,
        "name": target.name,
        "size": size,
        "encoding": encoding,
        "content": text,
    }
