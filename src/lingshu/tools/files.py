"""文件工具：read_file / write_file / str_replace。"""

from __future__ import annotations

from lingshu.textcodec import decode_text_with_encoding, is_mostly_binary
from lingshu.tools.base import (
    ToolContext,
    ToolRegistry,
    ToolSpec,
    err,
    ok,
    resolved_workdir,
    safe_path,
)

_MAX_BYTES = 256_000


def _rel(ctx: ToolContext, path) -> str:
    return str(path.relative_to(resolved_workdir(ctx))).replace("\\", "/")


def _read_file(ctx: ToolContext, args: dict) -> str:
    path = safe_path(ctx, str(args.get("path", "")))
    if not path.exists():
        return err(f"文件不存在: {_rel(ctx, path)}")
    if path.is_dir():
        return err(f"这是目录，请用 glob: {_rel(ctx, path)}")
    data = path.read_bytes()
    if len(data) > _MAX_BYTES:
        return err(f"文件过大（>{_MAX_BYTES} 字节），请用 offset/limit 分段读取", size=len(data))
    if is_mostly_binary(data):
        return err("文件看起来像二进制，无法作为文本读取", size=len(data))
    text, encoding = decode_text_with_encoding(data)

    lines = text.splitlines()
    offset = int(args.get("offset") or 1)
    limit = args.get("limit")
    if offset < 1:
        offset = 1
    start = offset - 1
    end = start + int(limit) if limit else len(lines)
    sliced = lines[start:end]
    numbered = "\n".join(f"{i + start + 1:>5}|{line}" for i, line in enumerate(sliced))
    return ok(
        path=_rel(ctx, path),
        total_lines=len(lines),
        shown_from=offset,
        shown_to=min(end, len(lines)),
        encoding=encoding,
        content=numbered,
    )


def _write_file(ctx: ToolContext, args: dict) -> str:
    path = safe_path(ctx, str(args.get("path", "")))
    content = args.get("content")
    if content is None:
        return err("缺少 content")
    if getattr(ctx, "confirm_writes", False) and not ctx.auto_approve:
        rel = _rel(ctx, path)
        if ctx.confirm is None or not ctx.confirm(f"写入文件需要批准：{rel}"):
            return err("用户拒绝写入文件", path=rel)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = content if isinstance(content, str) else str(content)
    path.write_text(text, encoding="utf-8", newline="\n")
    rel = _rel(ctx, path)
    return ok(path=rel, bytes=len(text.encode("utf-8")), lines=text.count("\n") + (1 if text else 0))


def _str_replace(ctx: ToolContext, args: dict) -> str:
    path = safe_path(ctx, str(args.get("path", "")))
    old = args.get("old_string")
    new = args.get("new_string")
    replace_all = bool(args.get("replace_all") or False)
    if old is None or new is None:
        return err("需要 old_string 与 new_string")
    if getattr(ctx, "confirm_writes", False) and not ctx.auto_approve:
        rel = _rel(ctx, path)
        if ctx.confirm is None or not ctx.confirm(f"修改文件需要批准：{rel}"):
            return err("用户拒绝修改文件", path=rel)
    if not path.exists():
        return err(f"文件不存在: {_rel(ctx, path)}")
    raw = path.read_bytes()
    if is_mostly_binary(raw):
        return err("文件看起来像二进制，无法做文本替换")
    text, encoding = decode_text_with_encoding(raw)
    count = text.count(old)
    if count == 0:
        return err("未找到 old_string，请先 read_file 核对原文")
    if count > 1 and not replace_all:
        return err(f"old_string 出现 {count} 次，请提供更唯一的上下文，或设 replace_all=true")
    updated = text.replace(old, new) if replace_all else text.replace(old, new, 1)
    # 保留原文件编码，避免把 GBK 日志误写成 UTF-8
    write_enc = "utf-8" if encoding in {"utf-8", "utf-8-sig"} else encoding
    path.write_bytes(updated.encode(write_enc))
    rel = _rel(ctx, path)
    return ok(path=rel, replacements=count if replace_all else 1, encoding=write_enc)


def register(registry: ToolRegistry) -> None:
    registry.register(
        ToolSpec(
            name="read_file",
            description="读取工作目录内的文本文件。可选用 1-based offset 与 limit（行）。",
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "相对工作目录的路径"},
                    "offset": {"type": "integer", "description": "起始行号，从 1 开始"},
                    "limit": {"type": "integer", "description": "读取行数"},
                },
                "required": ["path"],
            },
            handler=_read_file,
        )
    )
    registry.register(
        ToolSpec(
            name="write_file",
            description="将完整内容写入文件（覆盖或新建）。不要对大文件整文件重写，优先 str_replace。",
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["path", "content"],
            },
            handler=_write_file,
        )
    )
    registry.register(
        ToolSpec(
            name="str_replace",
            description="在文件中精确替换一段文本。old_string 必须能唯一匹配，除非 replace_all。",
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "old_string": {"type": "string"},
                    "new_string": {"type": "string"},
                    "replace_all": {"type": "boolean"},
                },
                "required": ["path", "old_string", "new_string"],
            },
            handler=_str_replace,
        )
    )
