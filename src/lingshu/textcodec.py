"""跨平台文本解码：优先 UTF-8，再回退中文 Windows 常见的 GB 系编码。

在 locale 为 GBK 的 Windows 上，``subprocess`` 的 ``text=True`` 会把 Git/工具输出的
UTF-8 字节误解成乱码，并在遇到非法 GBK 序列时于 reader 线程抛
``UnicodeDecodeError``。统一用本模块按字节解码可避免这两类问题。
"""

from __future__ import annotations

from typing import Final

# GB18030 覆盖 GBK/cp936；列在 UTF-8 之后作为中文 Windows 文本回退
_FALLBACK_ENCODINGS: Final[tuple[str, ...]] = ("gb18030", "cp936", "gbk", "latin-1")


def decode_text(data: bytes) -> str:
    """将字节解码为 str：UTF-8 优先，失败则尝试 GB 系编码。"""
    text, _enc = decode_text_with_encoding(data)
    return text


def decode_text_with_encoding(data: bytes) -> tuple[str, str]:
    """同 :func:`decode_text`，并返回实际使用的编码名。"""
    if not data:
        return "", "utf-8"

    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8", errors="replace"), "utf-8-sig"

    try:
        return data.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        pass

    for enc in _FALLBACK_ENCODINGS:
        try:
            return data.decode(enc), enc
        except UnicodeDecodeError:
            continue

    return data.decode("utf-8", errors="replace"), "utf-8"


def is_mostly_binary(data: bytes) -> bool:
    """粗略判断是否像二进制（含大量 NUL），避免把二进制当 GBK 文本。"""
    if not data:
        return False
    sample = data[:8192]
    if b"\x00" in sample:
        return True
    # 不可打印控制字符占比过高（排除常见空白）
    ctrl = sum(1 for b in sample if b < 9 or (13 < b < 32) or b == 127)
    return (ctrl / max(len(sample), 1)) > 0.30
