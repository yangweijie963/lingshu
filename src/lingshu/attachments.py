"""本地附件存储与多模态上下文组装（不写入用户工作区）。"""

from __future__ import annotations

import base64
import json
import mimetypes
import re
import secrets
from pathlib import Path
from typing import Any

from lingshu.textcodec import decode_text, is_mostly_binary
from lingshu.workspace_fs import resolve_under

ATTACHMENTS_ROOT = Path.home() / ".lingshu" / "attachments"
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_INJECT_CHARS = 64 * 1024
MAX_ATTACHMENTS_PER_MESSAGE = 10
_ID_RE = re.compile(r"^[0-9a-f]{32}$")

_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg"}
_TEXT_EXTS = {
    ".txt",
    ".md",
    ".markdown",
    ".py",
    ".js",
    ".ts",
    ".tsx",
    ".jsx",
    ".json",
    ".toml",
    ".yaml",
    ".yml",
    ".xml",
    ".html",
    ".css",
    ".scss",
    ".less",
    ".rs",
    ".go",
    ".java",
    ".kt",
    ".c",
    ".h",
    ".cpp",
    ".hpp",
    ".cs",
    ".rb",
    ".php",
    ".sh",
    ".bash",
    ".zsh",
    ".ps1",
    ".bat",
    ".cmd",
    ".sql",
    ".r",
    ".swift",
    ".m",
    ".mm",
    ".vue",
    ".svelte",
    ".ini",
    ".cfg",
    ".conf",
    ".env",
    ".gitignore",
    ".dockerignore",
    ".csv",
    ".tsv",
    ".log",
    ".rst",
    ".tex",
    ".lua",
    ".pl",
    ".pm",
}


def is_valid_attachment_id(attachment_id: str) -> bool:
    return bool(_ID_RE.fullmatch(attachment_id or ""))


def sanitize_filename(name: str) -> str:
    """只保留 basename，去掉目录与 ``..`` 组件。"""
    raw = (name or "").strip().replace("\\", "/")
    base = Path(raw).name
    if not base or base in {".", ".."}:
        return "file"
    # 再挡一层隐藏的路径分隔
    base = base.replace("/", "_").replace("\\", "_")
    return base[:200]


def classify_kind(*, name: str, mime: str, data: bytes) -> str:
    mime_l = (mime or "").strip().lower()
    suffix = Path(name).suffix.lower()
    if mime_l.startswith("image/") or suffix in _IMAGE_EXTS:
        return "image"
    if mime_l.startswith("text/") or suffix in _TEXT_EXTS:
        return "text"
    if is_mostly_binary(data):
        return "binary"
    # 无 NUL 且控制字符不多：按文本处理
    if mime_l in {"application/json", "application/xml", "application/javascript"}:
        return "text"
    if suffix in _TEXT_EXTS:
        return "text"
    return "binary"


def _guess_mime(name: str, mime: str) -> str:
    given = (mime or "").strip()
    if given and given != "application/octet-stream":
        return given
    guessed, _ = mimetypes.guess_type(name)
    return guessed or "application/octet-stream"


def store_attachment(*, name: str, mime: str, data_b64: str) -> dict[str, Any]:
    """解码并写入 ``~/.lingshu/attachments/<id>/``，返回元数据。"""
    safe_name = sanitize_filename(name)
    try:
        raw = base64.b64decode(data_b64 or "", validate=False)
    except Exception as exc:
        raise ValueError("data_b64 无效") from exc
    if len(raw) > MAX_FILE_BYTES:
        raise ValueError(f"文件过大（上限 {MAX_FILE_BYTES // (1024 * 1024)} MB）")
    if not raw and data_b64:
        # 空文件允许；非法 base64 已在上面处理
        pass

    mime_final = _guess_mime(safe_name, mime)
    kind = classify_kind(name=safe_name, mime=mime_final, data=raw)
    attachment_id = secrets.token_hex(16)
    folder = ATTACHMENTS_ROOT / attachment_id
    folder.mkdir(parents=True, exist_ok=True)
    try:
        folder.chmod(0o700)
    except OSError:
        pass

    blob_path = folder / "blob"
    meta_path = folder / "meta.json"
    blob_path.write_bytes(raw)
    meta = {
        "id": attachment_id,
        "name": safe_name,
        "size": len(raw),
        "mime": mime_final,
        "kind": kind,
    }
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        blob_path.chmod(0o600)
        meta_path.chmod(0o600)
    except OSError:
        pass
    return dict(meta)


def load_attachment(attachment_id: str) -> tuple[dict[str, Any], bytes]:
    if not is_valid_attachment_id(attachment_id):
        raise ValueError("附件 id 无效")
    folder = ATTACHMENTS_ROOT / attachment_id
    meta_path = folder / "meta.json"
    blob_path = folder / "blob"
    if not meta_path.is_file() or not blob_path.is_file():
        raise FileNotFoundError("附件不存在")
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise FileNotFoundError("附件元数据损坏") from exc
    if not isinstance(meta, dict):
        raise FileNotFoundError("附件元数据损坏")
    data = blob_path.read_bytes()
    return meta, data


def normalize_attachment_refs(raw: Any) -> list[str]:
    """把 ``[{id}]`` / ``[id]`` 规范成 id 列表。"""
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError("attachments 必须是数组")
    if len(raw) > MAX_ATTACHMENTS_PER_MESSAGE:
        raise ValueError(f"单条消息最多 {MAX_ATTACHMENTS_PER_MESSAGE} 个附件")
    ids: list[str] = []
    for item in raw:
        if isinstance(item, str):
            aid = item.strip()
        elif isinstance(item, dict):
            aid = str(item.get("id") or "").strip()
        else:
            raise ValueError("attachments 项格式无效")
        if not aid:
            raise ValueError("attachments 缺少 id")
        if not is_valid_attachment_id(aid):
            raise ValueError("附件 id 无效")
        ids.append(aid)
    return ids


def normalize_workspace_paths(raw: Any) -> list[str]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError("workspace_paths 必须是数组")
    if len(raw) > MAX_ATTACHMENTS_PER_MESSAGE:
        raise ValueError(f"单条消息最多 {MAX_ATTACHMENTS_PER_MESSAGE} 个工作区引用")
    out: list[str] = []
    for item in raw:
        path = str(item or "").strip().replace("\\", "/")
        if not path:
            raise ValueError("workspace_paths 含空路径")
        if path.startswith("@"):
            path = path[1:]
        out.append(path)
    return out


def _truncate_note(name: str, truncated: bool) -> str:
    if truncated:
        return f"（已截断至约 {MAX_INJECT_CHARS // 1024} KB）"
    return ""


def _read_text_capped(data: bytes) -> tuple[str, bool]:
    text = decode_text(data)
    if len(text) <= MAX_INJECT_CHARS:
        return text, False
    return text[:MAX_INJECT_CHARS], True


def format_size(num: int) -> str:
    n = float(max(0, int(num)))
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            if unit == "B":
                return f"{int(n)} {unit}"
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{int(n)} B"


def build_message_content(
    text: str,
    *,
    workdir: Path,
    attachment_ids: list[str] | None = None,
    workspace_paths: list[str] | None = None,
) -> tuple[Any, list[dict[str, Any]], list[str]]:
    """组装发给模型的 content，以及供事件/UI 使用的附件元数据。

    返回 ``(model_content, attachment_metas, workspace_paths)``。
    ``model_content`` 为 str，或含 image_url 的 OpenAI 兼容 parts 列表。
    """
    attachment_ids = list(attachment_ids or [])
    workspace_paths = list(workspace_paths or [])
    parts_text: list[str] = []
    image_parts: list[dict[str, Any]] = []
    attachment_metas: list[dict[str, Any]] = []

    user_text = (text or "").strip()
    if user_text:
        parts_text.append(user_text)

    for rel in workspace_paths:
        path = resolve_under(workdir, rel)
        if not path.is_file():
            raise ValueError(f"工作区文件不存在：{rel}")
        data = path.read_bytes()
        name = path.name
        if is_mostly_binary(data) and Path(name).suffix.lower() not in _TEXT_EXTS:
            size = len(data)
            parts_text.append(
                f"[工作区文件 {rel} · {format_size(size)}]\n"
                f"该文件为二进制格式，当前无法解析内容，仅提供文件名与大小供参考。"
            )
        else:
            body, truncated = _read_text_capped(data)
            note = _truncate_note(rel, truncated)
            parts_text.append(f"[工作区文件 {rel}{note}]\n{body}")

    for aid in attachment_ids:
        meta, data = load_attachment(aid)
        attachment_metas.append(
            {
                "id": meta.get("id", aid),
                "name": meta.get("name") or "file",
                "size": int(meta.get("size") or len(data)),
                "mime": meta.get("mime") or "application/octet-stream",
                "kind": meta.get("kind") or "binary",
            }
        )
        kind = attachment_metas[-1]["kind"]
        name = attachment_metas[-1]["name"]
        size = attachment_metas[-1]["size"]
        mime = attachment_metas[-1]["mime"]
        if kind == "image":
            b64 = base64.b64encode(data).decode("ascii")
            image_parts.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:{mime};base64,{b64}"},
                }
            )
            parts_text.append(
                f"[用户上传的图片附件 {name} · {format_size(size)}；像素已随消息提供，"
                f"请直接依据图片内容回答，不要到工作区查找同名文件]"
            )
        elif kind == "text":
            body, truncated = _read_text_capped(data)
            note = _truncate_note(name, truncated)
            parts_text.append(
                f"[用户上传的附件 {name}{note} — 全文如下，请直接依据其内容回答，"
                f"不要到工作区查找同名文件]\n{body}"
            )
        else:
            parts_text.append(
                f"[用户上传的附件 {name} · {format_size(size)} · {mime}]\n"
                f"该二进制格式当前无法解析内容，仅提供文件名与大小供参考。"
                f"不要到工作区查找同名文件。"
            )

    text_block = "\n\n".join(parts_text).strip()
    if not text_block and not image_parts:
        text_block = ""

    if image_parts:
        content: list[dict[str, Any]] = []
        if text_block:
            content.append({"type": "text", "text": text_block})
        else:
            content.append({"type": "text", "text": "请查看附件中的图片。"})
        content.extend(image_parts)
        return content, attachment_metas, workspace_paths

    return text_block, attachment_metas, workspace_paths


def content_to_text_only(content: Any, *, vision_unsupported_note: bool = False) -> str:
    """把多模态 content 压成纯文本（图片回退用）。"""
    note = ""
    if vision_unsupported_note:
        note = "（提示：当前模型不支持图片输入，已改为纯文本重试。）\n"
    if isinstance(content, str):
        return (note + content).strip()
    if not isinstance(content, list):
        return (note + str(content or "")).strip()
    chunks: list[str] = []
    for part in content:
        if not isinstance(part, dict):
            continue
        ptype = part.get("type")
        if ptype == "text":
            chunks.append(str(part.get("text") or ""))
        elif ptype == "image_url":
            url = ""
            iu = part.get("image_url")
            if isinstance(iu, dict):
                url = str(iu.get("url") or "")
            # 不把整段 base64 塞进提示，只留占位说明
            chunks.append("[图片附件：当前模型不支持视觉输入，已跳过像素数据]")
            _ = url  # 保留变量以免误删逻辑意图
    body = "\n\n".join(c for c in chunks if c).strip()
    return (note + body).strip()


def looks_like_vision_unsupported(exc: BaseException) -> bool:
    """判断错误是否像「模型/供应商不支持图片」。"""
    text = str(exc).lower()
    status_hit = "http 400" in text or "http 422" in text or ": 400" in text or ": 422" in text
    # 无明确状态码时，仍可根据关键词判断
    markers = (
        "image",
        "vision",
        "multimodal",
        "image_url",
        "does not support",
        "unsupported",
        "not support",
        "invalid content",
        "content type",
        "media type",
    )
    marker_hit = any(m in text for m in markers)
    if status_hit and marker_hit:
        return True
    # 部分网关只返回模糊 400 + image 关键字
    if ("400" in text or "422" in text) and marker_hit:
        return True
    return False
