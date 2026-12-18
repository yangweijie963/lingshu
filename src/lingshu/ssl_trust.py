"""系统证书信任：让 HTTPS 客户端使用操作系统信任库（含企业根 CA）。

``httpx`` / ``certifi`` 默认不读取 Windows 证书存储。公司 SSL 检查代理
把企业根 CA 装进系统信任库时，会出现
``SSL: CERTIFICATE_VERIFY_FAILED``（证书链中有自签名证书）。

本模块用 ``truststore`` 对接 OS 信任库；不可用时回退到默认验证，
**绝不**关闭 SSL 校验（``verify=False``）。
"""

from __future__ import annotations

import ssl
from typing import Any

_injected = False


def configure_system_truststore() -> bool:
    """将 ``truststore`` 注入标准库 ``ssl``，使 urllib 等也信任 OS 证书。

    可安全多次调用；成功返回 ``True``，不可用或失败时返回 ``False``。
    """
    global _injected
    if _injected:
        return True
    try:
        import truststore

        truststore.inject_into_ssl()
        _injected = True
        return True
    except Exception:
        return False


def build_ssl_context() -> ssl.SSLContext | None:
    """构建供 ``httpx.Client(verify=...)`` 使用的 SSL 上下文。

    优先 ``truststore.SSLContext``（OS 信任库）；不可用时返回 ``None``，
    调用方应省略 ``verify`` 以使用 httpx/certifi 默认验证。
    """
    try:
        import truststore

        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except Exception:
        return None


def httpx_verify_arg() -> Any:
    """``httpx.Client`` 的 ``verify`` 参数：SSLContext 或 ``True``（默认）。"""
    ctx = build_ssl_context()
    return ctx if ctx is not None else True
