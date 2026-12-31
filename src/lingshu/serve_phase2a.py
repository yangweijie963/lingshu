"""Phase 2A HTTP 路由：终端 SSE、计划模式、Worktree、Skills/MCP/插件。"""

from __future__ import annotations

import base64
import json
import queue
import time
from typing import Any
from urllib.parse import parse_qs, unquote


def _parts(path: str) -> list[str]:
    """Split and URL-decode path segments. Leading empty segment preserved.

    Example: ``/v1/mcp/servers/r2-http-probe`` →
    ``['', 'v1', 'mcp', 'servers', 'r2-http-probe']``
    """
    return [unquote(p) for p in (path or "").split("/")]


def _thread_id(path: str) -> str:
    # /v1/threads/{tid}/...
    parts = _parts(path)
    return parts[3] if len(parts) > 3 else ""


def _skill_name(path: str) -> str:
    # /v1/skills/{name}[/enabled]
    parts = _parts(path)
    return parts[3] if len(parts) > 3 else ""


def _plugin_id(path: str) -> str:
    # /v1/plugins/{id}[/enabled]
    parts = _parts(path)
    return parts[3] if len(parts) > 3 else ""


def _mcp_server_name(path: str) -> str:
    """Extract MCP server name from ``/v1/mcp/servers/{name}[/...]``.

    Note: segment index is **4** (not 3) — index 3 is the literal ``servers``.
    """
    parts = _parts(path)
    # ['', 'v1', 'mcp', 'servers', '{name}', ...]
    if len(parts) > 4 and parts[1] == "v1" and parts[2] == "mcp" and parts[3] == "servers":
        return parts[4]
    return ""


def handle_get(handler: Any, path: str, qs: dict[str, list[str]]) -> bool:
    hub = handler.server.hub
    if path == "/v1/git/info":
        handler._json(200, hub.git_repo_info())
        return True
    if path == "/v1/terminal/shells":
        handler._json(200, hub.list_terminal_shells())
        return True
    if path == "/v1/skills":
        handler._json(200, hub.list_skills())
        return True
    if path.startswith("/v1/skills/") and path.count("/") == 3:
        name = _skill_name(path)
        try:
            handler._json(200, hub.read_skill(name))
        except KeyError:
            handler._json(404, {"error": "Skill 不存在"})
        return True
    if path == "/v1/mcp/servers":
        handler._json(200, hub.list_mcp_servers())
        return True
    if path == "/v1/plugins":
        handler._json(200, hub.list_plugins())
        return True
    if path.startswith("/v1/threads/") and path.endswith("/terminal/stream"):
        tid = _thread_id(path)
        _sse_terminal(handler, hub, tid)
        return True
    if path.startswith("/v1/threads/") and path.endswith("/terminal"):
        tid = _thread_id(path)
        lines = 80
        try:
            lines = int((qs.get("lines") or ["80"])[0])
        except (TypeError, ValueError):
            lines = 80
        try:
            handler._json(200, hub.terminal_read(tid, lines=lines))
        except KeyError:
            handler._json(404, {"error": "会话不存在"})
        return True
    if path.startswith("/v1/threads/") and path.endswith("/worktree/changes"):
        tid = _thread_id(path)
        try:
            handler._json(200, hub.worktree_changes(tid))
        except KeyError:
            handler._json(404, {"error": "会话不存在"})
        except ValueError as exc:
            handler._json(400, {"error": str(exc)})
        return True
    # workspace 可选 thread_id
    if path == "/v1/workspace/diff":
        scope = (qs.get("scope") or ["unstaged"])[0]
        tid = (qs.get("thread_id") or [""])[0] or None
        payload = hub.workspace_diff(scope=str(scope or "unstaged"), thread_id=tid)
        blob = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        handler._send(
            200,
            blob,
            extra={"Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store"},
        )
        return True
    if path == "/v1/workspace/files":
        rel = (qs.get("path") or [""])[0]
        query = (qs.get("q") or [""])[0]
        tid = (qs.get("thread_id") or [""])[0] or None
        try:
            handler._json(
                200,
                hub.list_workspace_files(path=str(rel or ""), q=str(query or ""), thread_id=tid),
            )
        except FileNotFoundError as exc:
            handler._json(404, {"error": str(exc)})
        except ValueError as exc:
            handler._json(400, {"error": str(exc)})
        return True
    if path == "/v1/workspace/file":
        rel = (qs.get("path") or [""])[0]
        tid = (qs.get("thread_id") or [""])[0] or None
        if not str(rel or "").strip():
            handler._json(400, {"error": "缺少 path"})
            return True
        try:
            handler._json(200, hub.read_workspace_file(str(rel), thread_id=tid))
        except FileNotFoundError as exc:
            handler._json(404, {"error": str(exc)})
        except ValueError as exc:
            handler._json(400, {"error": str(exc)})
        return True
    return False


def handle_post(handler: Any, path: str, body: dict[str, Any]) -> bool:
    hub = handler.server.hub
    if path == "/v1/threads":
        title = str(body.get("title") or "")
        mode = str(body.get("mode") or body.get("session_mode") or "local")
        run_setup = body.get("run_setup", True) is not False
        handler._json(201, hub.create_thread(title, mode=mode, run_setup=run_setup))
        return True
    if path == "/v1/terminal/default":
        shell = str(body.get("shell") or body.get("id") or "")
        handler._json(200, hub.set_default_terminal(shell))
        return True
    if path.startswith("/v1/threads/") and path.endswith("/plan_mode"):
        tid = _thread_id(path)
        enabled = bool(body.get("enabled"))
        handler._json(200, hub.set_plan_mode(tid, enabled))
        return True
    if path.startswith("/v1/threads/") and path.endswith("/plan_action"):
        tid = _thread_id(path)
        action = str(body.get("action") or "")
        handler._json(202, hub.plan_action(tid, action))
        return True
    if path.startswith("/v1/threads/") and path.endswith("/terminal/open"):
        tid = _thread_id(path)
        cols = int(body.get("cols") or 120)
        rows = int(body.get("rows") or 32)
        shell = body.get("shell")
        handler._json(
            200,
            hub.terminal_open(tid, cols=cols, rows=rows, shell=str(shell) if shell else None),
        )
        return True
    if path.startswith("/v1/threads/") and path.endswith("/terminal/input"):
        tid = _thread_id(path)
        handler._json(
            200,
            hub.terminal_input(
                tid,
                data=str(body.get("data") or body.get("text") or ""),
                data_b64=str(body.get("data_b64") or ""),
            ),
        )
        return True
    if path.startswith("/v1/threads/") and path.endswith("/terminal/resize"):
        tid = _thread_id(path)
        handler._json(
            200,
            hub.terminal_resize(tid, int(body.get("cols") or 120), int(body.get("rows") or 32)),
        )
        return True
    if path.startswith("/v1/threads/") and path.endswith("/worktree/handoff"):
        tid = _thread_id(path)
        strategy = str(body.get("strategy") or "merge")
        handler._json(200, hub.worktree_handoff(tid, strategy=strategy))
        return True
    if path == "/v1/skills/import":
        handler._json(
            200,
            hub.import_skill(str(body.get("path") or ""), user_level=body.get("user_level", True) is not False),
        )
        return True
    if path == "/v1/skills":
        handler._json(
            201,
            hub.create_skill(
                str(body.get("name") or ""),
                str(body.get("description") or ""),
                str(body.get("body") or ""),
            ),
        )
        return True
    if path.startswith("/v1/skills/") and path.endswith("/enabled"):
        name = _skill_name(path)
        handler._json(200, hub.set_skill_enabled(name, bool(body.get("enabled"))))
        return True
    if path == "/v1/mcp/servers":
        name = str(body.get("name") or "")
        config = body.get("config") if isinstance(body.get("config"), dict) else {
            k: v for k, v in body.items() if k not in {"name", "scope"}
        }
        scope = str(body.get("scope") or "user")
        handler._json(200, hub.upsert_mcp_server(name, config, scope=scope))
        return True
    if path.startswith("/v1/mcp/servers/") and path.endswith("/test"):
        name = _mcp_server_name(path)
        handler._json(200, hub.test_mcp_server(name))
        return True
    if path.startswith("/v1/mcp/servers/") and path.endswith("/enabled"):
        name = _mcp_server_name(path)
        handler._json(200, hub.set_mcp_enabled(name, bool(body.get("enabled"))))
        return True
    if path == "/v1/plugins/import":
        handler._json(200, hub.import_plugin(str(body.get("path") or "")))
        return True
    if path.startswith("/v1/plugins/") and path.endswith("/enabled"):
        pid = _plugin_id(path)
        handler._json(200, hub.set_plugin_enabled(pid, bool(body.get("enabled"))))
        return True
    if path == "/v1/workspace/terminal":
        command = str(body.get("command") or "").strip()
        tid = str(body.get("thread_id") or "") or None
        handler._json(200, hub.run_terminal(command, thread_id=tid))
        return True
    if path == "/v1/workspace/git":
        action = str(body.get("action") or "").strip()
        paths = body.get("paths") or []
        if not isinstance(paths, list):
            handler._json(400, {"error": "paths 必须是数组"})
            return True
        hunk = body.get("hunk")
        hunk_s = str(hunk) if isinstance(hunk, str) else None
        tid = str(body.get("thread_id") or "") or None
        handler._json(
            200,
            hub.workspace_git(
                action=action,
                paths=[str(p) for p in paths],
                hunk=hunk_s,
                thread_id=tid,
            ),
        )
        return True
    return False


def handle_patch(handler: Any, path: str, body: dict[str, Any]) -> bool:
    hub = handler.server.hub
    if path == "/v1/settings":
        if "default_terminal" in body:
            shell = body.get("default_terminal")
            if not isinstance(shell, str):
                handler._json(400, {"error": "default_terminal 必须是字符串"})
                return True
            hub.set_default_terminal(shell)
            # 让原有 settings 处理器继续处理其他字段：返回 False 不合适；
            # 这里只处理 default_terminal 时仍返回 False 让原逻辑跑——但会重复。
            # 调用方在 settings 分支内直接读 body。
        return False
    if path.startswith("/v1/mcp/servers/") and path.count("/") == 4:
        # /v1/mcp/servers/{name} → parts[4] 才是 name（parts[3] == "servers"）
        name = _mcp_server_name(path)
        if not name or name in {"test", "enabled"}:
            handler._json(400, {"error": "MCP 服务器名称无效"})
            return True
        config = body.get("config") if isinstance(body.get("config"), dict) else body
        scope = str(body.get("scope") or "user")
        handler._json(200, hub.upsert_mcp_server(name, dict(config), scope=scope))
        return True
    return False


def handle_delete(handler: Any, path: str, qs: dict[str, list[str]] | None = None) -> bool:
    hub = handler.server.hub
    qs = qs or {}
    if path.startswith("/v1/threads/") and path.count("/") == 3:
        tid = _thread_id(path)
        cleanup = (qs.get("cleanup_worktree") or [""])[0]
        flag = None
        if cleanup.lower() in {"1", "true", "yes"}:
            flag = True
        elif cleanup.lower() in {"0", "false", "no"}:
            flag = False
        try:
            handler._json(200, hub.delete_thread(tid, cleanup_worktree=flag))
        except KeyError:
            handler._json(404, {"error": "会话不存在"})
        return True
    if path.startswith("/v1/mcp/servers/") and path.count("/") == 4:
        # Bugfix: 旧代码用 parts[3] 得到字面量 "servers"，真正 name 在 parts[4]
        name = _mcp_server_name(path)
        if not name:
            handler._json(400, {"error": "MCP 服务器名称无效"})
            return True
        scope = (qs.get("scope") or ["user"])[0]
        try:
            handler._json(200, hub.delete_mcp_server(name, scope=str(scope)))
        except RuntimeError as exc:
            handler._json(400, {"error": str(exc)})
        return True
    if path.startswith("/v1/plugins/") and path.count("/") == 3:
        pid = _plugin_id(path)
        handler._json(200, hub.uninstall_plugin(pid))
        return True
    return False


def _sse_terminal(handler: Any, hub: Any, tid: str) -> None:
    try:
        q = hub.subscribe_terminal(tid)
    except KeyError:
        handler._json(404, {"error": "会话不存在"})
        return
    handler.send_response(200)
    handler.send_header("Content-Type", "text/event-stream; charset=utf-8")
    handler.send_header("Cache-Control", "no-cache")
    handler.send_header("Connection", "keep-alive")
    handler.end_headers()
    try:
        # 先推 history
        session = hub.terminal_open(tid)
        hist_b64 = session.get("history_b64") or ""
        if hist_b64:
            handler.wfile.write(f"event: history\ndata: {json.dumps({'data_b64': hist_b64})}\n\n".encode())
            handler.wfile.flush()
        deadline = time.time() + 600
        while time.time() < deadline:
            try:
                chunk = q.get(timeout=15)
            except queue.Empty:
                handler.wfile.write(b": ping\n\n")
                handler.wfile.flush()
                continue
            if chunk is None:
                break
            payload = json.dumps({"data_b64": base64.b64encode(chunk).decode("ascii")})
            handler.wfile.write(f"event: data\ndata: {payload}\n\n".encode())
            handler.wfile.flush()
    except (BrokenPipeError, ConnectionResetError, OSError):
        pass
    finally:
        unsub = getattr(q, "_lingshu_unsub", None)
        if callable(unsub):
            try:
                unsub()
            except Exception:
                pass
