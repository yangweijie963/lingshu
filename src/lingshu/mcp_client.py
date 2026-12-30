"""轻量 MCP 客户端：STDIO（Windows 无黑框）+ Streamable HTTP。

实现 initialize / tools/list / tools/call，工具动态挂到 Agent 注册表，
审批复用灵枢三档权限机制。
"""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import ProxyHandler, Request, build_opener, urlopen

from lingshu.procutil import windows_no_window_kwargs
from lingshu.redact import redact_text
from lingshu.textcodec import decode_text

_MASK_RE_SUFFIX = 4


def lingshu_home() -> Path:
    return Path.home() / ".lingshu"


def mcp_config_paths(workdir: Path | None = None) -> list[Path]:
    paths = [lingshu_home() / "mcp.json"]
    if workdir:
        paths.append(Path(workdir).expanduser().resolve() / ".lingshu" / "mcp.json")
    return paths


def load_mcp_config(workdir: Path | None = None) -> dict[str, Any]:
    merged: dict[str, Any] = {"servers": {}}
    for path in mcp_config_paths(workdir):
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict):
            continue
        servers = data.get("mcpServers") or data.get("servers") or {}
        if isinstance(servers, dict):
            for name, cfg in servers.items():
                if isinstance(cfg, dict):
                    merged["servers"][str(name)] = dict(cfg)
    return merged


def save_user_mcp_config(servers: dict[str, Any]) -> Path:
    path = lingshu_home() / "mcp.json"
    lingshu_home().mkdir(parents=True, exist_ok=True)
    payload = {"mcpServers": servers}
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        tmp.chmod(0o600)
    except OSError:
        pass
    tmp.replace(path)
    return path


def save_project_mcp_config(workdir: Path, servers: dict[str, Any]) -> Path:
    root = Path(workdir).expanduser().resolve() / ".lingshu"
    root.mkdir(parents=True, exist_ok=True)
    path = root / "mcp.json"
    payload = {"mcpServers": servers}
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)
    return path


def mask_secret(value: str | None) -> str:
    """脱敏密钥：保留末尾若干位，如 ****1093。"""
    text = str(value or "")
    if not text:
        return ""
    if len(text) <= _MASK_RE_SUFFIX:
        return "*" * len(text)
    return ("*" * 4) + text[-_MASK_RE_SUFFIX:]


def is_masked_secret(value: str | None, original: str | None = None) -> bool:
    """判断前端回传的是否为脱敏占位（未修改）。"""
    text = str(value or "").strip()
    if not text:
        return False
    if text == "***" or text == "********":
        return True
    if text.startswith("****") and len(text) >= 4 + min(_MASK_RE_SUFFIX, 1):
        if original and mask_secret(original) == text:
            return True
        # 形如 ****1093 的占位一律视为未改
        return all(ch == "*" for ch in text[:-_MASK_RE_SUFFIX]) if len(text) > _MASK_RE_SUFFIX else True
    return False


def redact_mcp_config_for_ui(cfg: dict[str, Any]) -> dict[str, Any]:
    """脱敏展示：Bearer token / env 密钥。绝不回传明文 bearer_token/token。"""
    out: dict[str, Any] = {}
    for k, v in (cfg or {}).items():
        if not isinstance(v, dict):
            out[k] = v
            continue
        item = dict(v)
        headers = item.get("headers")
        if isinstance(headers, dict):
            safe_h = {}
            for hk, hv in headers.items():
                if re_secret_header(str(hk)):
                    safe_h[hk] = mask_secret(str(hv)) if str(hv) else "***"
                else:
                    safe_h[hk] = redact_text(str(hv))
            item["headers"] = safe_h
        env = item.get("env")
        if isinstance(env, dict):
            item["env"] = {ek: "***" for ek in env}
        has_bearer = False
        for key in ("bearer_token", "token", "auth_token"):
            if item.get(key):
                has_bearer = True
                item[key] = mask_secret(str(item[key]))
        item["has_bearer_token"] = has_bearer or bool(
            isinstance(headers, dict)
            and any(re_secret_header(str(hk)) for hk in headers)
        )
        out[k] = item
    return out


def re_secret_header(name: str) -> bool:
    n = name.lower()
    return n in {"authorization", "x-api-key"} or "token" in n or "secret" in n or "key" in n


def is_loopback_url(url: str) -> bool:
    try:
        host = (urlparse(url).hostname or "").lower()
    except Exception:
        return False
    return host in {"127.0.0.1", "localhost", "::1"} or host.startswith("127.")


def merge_preserving_secrets(incoming: dict[str, Any], existing: dict[str, Any] | None) -> dict[str, Any]:
    """保存配置时：若 bearer_token/token 为脱敏占位，则保留磁盘上的原值。"""
    cfg = dict(incoming or {})
    prev = existing if isinstance(existing, dict) else {}
    for key in ("bearer_token", "token", "auth_token"):
        if key in cfg and is_masked_secret(str(cfg.get(key) or ""), str(prev.get(key) or "") or None):
            if prev.get(key):
                cfg[key] = prev[key]
            else:
                cfg.pop(key, None)
    headers = cfg.get("headers")
    prev_headers = prev.get("headers") if isinstance(prev.get("headers"), dict) else {}
    if isinstance(headers, dict):
        merged_h = dict(headers)
        for hk, hv in list(merged_h.items()):
            if re_secret_header(str(hk)) and is_masked_secret(str(hv), str(prev_headers.get(hk) or "") or None):
                if hk in prev_headers:
                    merged_h[hk] = prev_headers[hk]
        cfg["headers"] = merged_h
    return cfg


@dataclass
class McpTool:
    server: str
    name: str
    description: str = ""
    input_schema: dict[str, Any] = field(default_factory=dict)

    @property
    def qualified_name(self) -> str:
        # Agent 工具名：mcp_<server>_<tool>
        safe_server = "".join(c if c.isalnum() or c in "_-" else "_" for c in self.server)[:40]
        safe_tool = "".join(c if c.isalnum() or c in "_-" else "_" for c in self.name)[:60]
        return f"mcp_{safe_server}_{safe_tool}"


@dataclass
class McpServerState:
    name: str
    config: dict[str, Any]
    enabled: bool = True
    status: str = "idle"  # idle|connected|error
    error: str = ""
    tools: list[McpTool] = field(default_factory=list)
    _client: Any = None


class _StdioJsonRpc:
    def __init__(self, command: str, args: list[str], env: dict[str, str] | None = None) -> None:
        merged = {**os.environ, **(env or {})}
        # 去掉明显密钥回显风险：仍传入用户配置的 env
        self.proc = subprocess.Popen(
            [command, *args],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=merged,
            **windows_no_window_kwargs(),
        )
        self._lock = threading.Lock()
        self._id = 0
        self._stderr_tail: list[str] = []
        threading.Thread(target=self._drain_stderr, daemon=True).start()

    def _drain_stderr(self) -> None:
        assert self.proc.stderr is not None
        for line in self.proc.stderr:
            try:
                text = decode_text(line if isinstance(line, (bytes, bytearray)) else str(line).encode())
            except Exception:
                continue
            self._stderr_tail.append(text[:500])
            self._stderr_tail = self._stderr_tail[-20:]

    def request(self, method: str, params: dict[str, Any] | None = None, timeout: float = 30.0) -> dict[str, Any]:
        with self._lock:
            self._id += 1
            req_id = self._id
            payload = {"jsonrpc": "2.0", "id": req_id, "method": method}
            if params is not None:
                payload["params"] = params
            line = json.dumps(payload, ensure_ascii=False) + "\n"
            assert self.proc.stdin is not None
            self.proc.stdin.write(line.encode("utf-8"))
            self.proc.stdin.flush()
            assert self.proc.stdout is not None
            deadline = time.time() + timeout
            while time.time() < deadline:
                raw = self.proc.stdout.readline()
                if not raw:
                    raise RuntimeError("MCP STDIO 进程已退出：" + " ".join(self._stderr_tail[-3:]))
                text = decode_text(raw).strip()
                if not text:
                    continue
                try:
                    msg = json.loads(text)
                except json.JSONDecodeError:
                    continue
                if msg.get("id") != req_id:
                    continue
                if "error" in msg:
                    err = msg["error"]
                    raise RuntimeError(redact_text(str(err)))
                return msg.get("result") if isinstance(msg.get("result"), dict) else {"result": msg.get("result")}
            raise TimeoutError(f"MCP 请求超时：{method}")

    def notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        payload = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            payload["params"] = params
        line = json.dumps(payload, ensure_ascii=False) + "\n"
        assert self.proc.stdin is not None
        self.proc.stdin.write(line.encode("utf-8"))
        self.proc.stdin.flush()

    def close(self) -> None:
        try:
            if self.proc.poll() is None:
                self.proc.terminate()
        except Exception:
            pass


class _HttpJsonRpc:
    def __init__(self, url: str, headers: dict[str, str] | None = None) -> None:
        self.url = url
        self.headers = {k: str(v) for k, v in (headers or {}).items()}
        self._id = 0
        self._lock = threading.Lock()
        self._session = ""
        self._loopback = is_loopback_url(url)
        # 本机回环强制绕过系统代理，避免公司代理把 127.0.0.1 打成 502
        if self._loopback:
            self._opener = build_opener(ProxyHandler({}))
        else:
            self._opener = None

    def request(self, method: str, params: dict[str, Any] | None = None, timeout: float = 30.0) -> dict[str, Any]:
        with self._lock:
            self._id += 1
            req_id = self._id
            payload = {"jsonrpc": "2.0", "id": req_id, "method": method}
            if params is not None:
                payload["params"] = params
            body = json.dumps(payload).encode("utf-8")
            headers = {
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
                **self.headers,
            }
            if self._session:
                headers["Mcp-Session-Id"] = self._session
            req = Request(self.url, data=body, headers=headers, method="POST")
            try:
                opener = self._opener.open if self._opener is not None else urlopen
                with opener(req, timeout=timeout) as resp:
                    session = resp.headers.get("Mcp-Session-Id") or resp.headers.get("mcp-session-id")
                    if session:
                        self._session = session
                    raw = resp.read()
                    text = decode_text(raw)
            except HTTPError as exc:
                raise RuntimeError(f"MCP HTTP {exc.code}: {redact_text(exc.reason)}") from exc
            except URLError as exc:
                raise RuntimeError(f"MCP HTTP 连接失败：{redact_text(str(exc.reason))}") from exc

            # 支持纯 JSON 或极简 SSE data: 行
            msg = None
            if text.lstrip().startswith("{"):
                msg = json.loads(text)
            else:
                for line in text.splitlines():
                    if line.startswith("data:"):
                        chunk = line[5:].strip()
                        if chunk and chunk != "[DONE]":
                            try:
                                msg = json.loads(chunk)
                                break
                            except json.JSONDecodeError:
                                continue
            if not isinstance(msg, dict):
                raise RuntimeError("MCP HTTP 响应无法解析")
            if "error" in msg:
                raise RuntimeError(redact_text(str(msg["error"])))
            result = msg.get("result")
            return result if isinstance(result, dict) else {"result": result}

    def notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        try:
            self.request(method, params)
        except Exception:
            pass

    def close(self) -> None:
        return


class McpManager:
    def __init__(self) -> None:
        self.servers: dict[str, McpServerState] = {}
        self._lock = threading.Lock()

    def reload(self, workdir: Path | None = None) -> list[dict[str, Any]]:
        cfg = load_mcp_config(workdir)
        servers = cfg.get("servers") or {}
        with self._lock:
            # 关闭已移除的
            for name in list(self.servers):
                if name not in servers:
                    self._close_locked(name)
            for name, conf in servers.items():
                if not isinstance(conf, dict):
                    continue
                enabled = conf.get("enabled", True) is not False
                existing = self.servers.get(name)
                if existing is None:
                    self.servers[name] = McpServerState(name=name, config=dict(conf), enabled=enabled)
                else:
                    existing.config = dict(conf)
                    existing.enabled = enabled
        return self.list_servers()

    def list_servers(self) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self.servers.values())
        out = []
        for s in items:
            out.append(
                {
                    "name": s.name,
                    "enabled": s.enabled,
                    "status": s.status,
                    "error": redact_text(s.error) if s.error else "",
                    "transport": "stdio" if s.config.get("command") else "http",
                    "config": redact_mcp_config_for_ui({s.name: s.config}).get(s.name, {}),
                    "tools": [
                        {
                            "name": t.name,
                            "qualified_name": t.qualified_name,
                            "description": t.description,
                        }
                        for t in s.tools
                    ],
                }
            )
        return out

    def upsert_server(self, name: str, config: dict[str, Any], *, scope: str = "user", workdir: Path | None = None) -> dict[str, Any]:
        name = (name or "").strip()
        if not name:
            raise ValueError("服务器名称不能为空")
        if scope == "project":
            if workdir is None:
                raise ValueError("项目级 MCP 需要 workdir")
            proj_path = Path(workdir).expanduser().resolve() / ".lingshu" / "mcp.json"
            existing: dict[str, Any] = {}
            if proj_path.is_file():
                try:
                    data = json.loads(proj_path.read_text(encoding="utf-8"))
                    existing = dict(data.get("mcpServers") or data.get("servers") or {})
                except (OSError, json.JSONDecodeError):
                    existing = {}
            existing[name] = merge_preserving_secrets(dict(config), existing.get(name) if isinstance(existing.get(name), dict) else {})
            save_project_mcp_config(Path(workdir), existing)
        else:
            user_path = lingshu_home() / "mcp.json"
            existing = {}
            if user_path.is_file():
                try:
                    data = json.loads(user_path.read_text(encoding="utf-8"))
                    existing = dict(data.get("mcpServers") or data.get("servers") or {})
                except (OSError, json.JSONDecodeError):
                    existing = {}
            existing[name] = merge_preserving_secrets(dict(config), existing.get(name) if isinstance(existing.get(name), dict) else {})
            save_user_mcp_config(existing)
        self.reload(workdir)
        return {"ok": True, "server": next(s for s in self.list_servers() if s["name"] == name)}

    def _read_scope_servers(self, *, scope: str, workdir: Path | None) -> tuple[Path | None, dict[str, Any]]:
        if scope == "project":
            if workdir is None:
                return None, {}
            path = Path(workdir).expanduser().resolve() / ".lingshu" / "mcp.json"
        else:
            path = lingshu_home() / "mcp.json"
        if not path.is_file():
            return path, {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            servers = data.get("mcpServers") or data.get("servers") or {}
            return path, dict(servers) if isinstance(servers, dict) else {}
        except (OSError, json.JSONDecodeError):
            return path, {}

    def delete_server(self, name: str, *, scope: str = "user", workdir: Path | None = None) -> dict[str, Any]:
        """从指定作用域删除并落盘；默认同时尝试用户级，避免假成功。"""
        name = (name or "").strip()
        removed_from: list[str] = []

        def _delete_in(scope_name: str) -> bool:
            path, servers = self._read_scope_servers(scope=scope_name, workdir=workdir)
            if name not in servers:
                return False
            servers = dict(servers)
            servers.pop(name, None)
            if scope_name == "project":
                if workdir is None:
                    return False
                save_project_mcp_config(Path(workdir), servers)
            else:
                save_user_mcp_config(servers)
            # 校验落盘
            _path2, verify = self._read_scope_servers(scope=scope_name, workdir=workdir)
            if name in verify:
                raise RuntimeError(f"删除 MCP 后仍存在于 {scope_name} 配置：{path}")
            return True

        scopes = [scope]
        # 用户未显式指定 project 时，也清理用户级；显式 user 时额外扫一眼 project 以免残留
        if scope == "user" and workdir is not None:
            scopes.append("project")
        elif scope == "project":
            scopes.append("user")

        for sc in scopes:
            try:
                if _delete_in(sc):
                    removed_from.append(sc)
            except RuntimeError:
                raise
            except Exception:
                continue

        with self._lock:
            self._close_locked(name)
        self.reload(workdir)
        # 若两个作用域都没有该名，仍返回 ok（幂等）；但若磁盘仍能 load 到则失败
        still = any(s["name"] == name for s in self.list_servers())
        if still and not removed_from:
            # 可能在另一作用域；强制再删一次用户级空写
            path, servers = self._read_scope_servers(scope="user", workdir=workdir)
            if name in servers:
                servers.pop(name, None)
                save_user_mcp_config(servers)
                with self._lock:
                    self._close_locked(name)
                self.reload(workdir)
                still = any(s["name"] == name for s in self.list_servers())
        if still:
            raise RuntimeError(f"删除 MCP 服务器失败，配置中仍存在：{name}")
        return {"ok": True, "name": name, "removed_from": removed_from or [scope]}

    def set_enabled(self, name: str, enabled: bool, *, workdir: Path | None = None) -> dict[str, Any]:
        # 先确保内存中有该 server（可能因上次停用被误删，从磁盘 reload）
        self.reload(workdir)
        with self._lock:
            state = self.servers.get(name)
            if state is None:
                raise KeyError(name)
            state.enabled = bool(enabled)
            state.config["enabled"] = bool(enabled)
            cfg = dict(state.config)

        updated = False
        for scope_name in ("user", "project"):
            path, servers = self._read_scope_servers(scope=scope_name, workdir=workdir)
            if name not in servers or not isinstance(servers.get(name), dict):
                continue
            servers = dict(servers)
            servers[name] = dict(servers[name])
            servers[name]["enabled"] = bool(enabled)
            if scope_name == "project":
                if workdir is None:
                    continue
                save_project_mcp_config(Path(workdir), servers)
            else:
                save_user_mcp_config(servers)
            updated = True

        if not enabled:
            with self._lock:
                state = self.servers.get(name)
                if state is not None:
                    if state._client is not None:
                        try:
                            state._client.close()
                        except Exception:
                            pass
                        state._client = None
                    state.status = "idle"
                    state.tools = []
                    state.enabled = False
                    # 注意：停用时绝不 pop 出 self.servers，否则二次切换会 404
        return {
            "ok": True,
            "name": name,
            "enabled": bool(enabled),
            "persisted": updated,
            "config": redact_mcp_config_for_ui({name: cfg}).get(name),
        }

    def test_connection(self, name: str) -> dict[str, Any]:
        with self._lock:
            state = self.servers.get(name)
            if state is None:
                raise KeyError(name)
            cfg = dict(state.config)
        client = self._connect(cfg)
        try:
            init = client.request(
                "initialize",
                {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "lingshu", "version": "0.5.4"},
                },
            )
            client.notify("notifications/initialized", {})
            tools_result = client.request("tools/list", {})
            tools_raw = tools_result.get("tools") if isinstance(tools_result, dict) else None
            if not isinstance(tools_raw, list):
                tools_raw = []
            tools = []
            for t in tools_raw:
                if not isinstance(t, dict) or not t.get("name"):
                    continue
                tools.append(
                    McpTool(
                        server=name,
                        name=str(t["name"]),
                        description=str(t.get("description") or ""),
                        input_schema=t.get("inputSchema") if isinstance(t.get("inputSchema"), dict) else {},
                    )
                )
            with self._lock:
                state = self.servers.get(name)
                if state:
                    if state._client is not None:
                        try:
                            state._client.close()
                        except Exception:
                            pass
                    state._client = client
                    state.tools = tools
                    state.status = "connected"
                    state.error = ""
            return {
                "ok": True,
                "status": "connected",
                "initialize": {k: init.get(k) for k in ("protocolVersion", "serverInfo") if isinstance(init, dict)},
                "tools": [{"name": t.name, "qualified_name": t.qualified_name, "description": t.description} for t in tools],
            }
        except Exception as exc:
            try:
                client.close()
            except Exception:
                pass
            with self._lock:
                state = self.servers.get(name)
                if state:
                    state.status = "error"
                    state.error = str(exc)
                    state.tools = []
            return {"ok": False, "status": "error", "error": redact_text(str(exc))}

    def ensure_connected_tools(self, workdir: Path | None = None) -> list[McpTool]:
        self.reload(workdir)
        tools: list[McpTool] = []
        with self._lock:
            names = [s.name for s in self.servers.values() if s.enabled]
        for name in names:
            with self._lock:
                state = self.servers.get(name)
                if state and state.status == "connected" and state.tools:
                    tools.extend(state.tools)
                    continue
            result = self.test_connection(name)
            if result.get("ok"):
                with self._lock:
                    state = self.servers.get(name)
                    if state:
                        tools.extend(state.tools)
        return tools

    def call_tool(self, qualified_or_name: str, arguments: dict[str, Any], *, server: str | None = None) -> str:
        with self._lock:
            target: McpTool | None = None
            state: McpServerState | None = None
            for s in self.servers.values():
                if server and s.name != server:
                    continue
                for t in s.tools:
                    if t.qualified_name == qualified_or_name or t.name == qualified_or_name:
                        target = t
                        state = s
                        break
                if target:
                    break
            if target is None or state is None:
                raise KeyError(qualified_or_name)
            client = state._client
            cfg = dict(state.config)
            sname = state.name
            tname = target.name
        if client is None:
            self.test_connection(sname)
            with self._lock:
                state = self.servers[sname]
                client = state._client
        if client is None:
            raise RuntimeError(f"MCP 服务器未连接：{sname}")
        result = client.request("tools/call", {"name": tname, "arguments": arguments or {}})
        return redact_text(json.dumps(result, ensure_ascii=False, indent=2)[:32_000])

    def _connect(self, cfg: dict[str, Any]) -> Any:
        if cfg.get("command"):
            command = str(cfg["command"])
            args = cfg.get("args") or []
            if not isinstance(args, list):
                args = [str(args)]
            env = cfg.get("env") if isinstance(cfg.get("env"), dict) else {}
            return _StdioJsonRpc(command, [str(a) for a in args], {str(k): str(v) for k, v in env.items()})
        url = str(cfg.get("url") or "").strip()
        if not url:
            raise ValueError("MCP 配置需要 command（STDIO）或 url（HTTP）")
        headers = {}
        if isinstance(cfg.get("headers"), dict):
            headers.update({str(k): str(v) for k, v in cfg["headers"].items()})
        token = str(cfg.get("bearer_token") or cfg.get("token") or cfg.get("auth_token") or "").strip()
        if token and "Authorization" not in headers and "authorization" not in {h.lower() for h in headers}:
            headers["Authorization"] = f"Bearer {token}"
        return _HttpJsonRpc(url, headers)

    def _close_locked(self, name: str) -> None:
        """关闭客户端并从内存移除（仅用于删除服务器）。"""
        state = self.servers.pop(name, None)
        if state and state._client is not None:
            try:
                state._client.close()
            except Exception:
                pass


mcp_manager = McpManager()
