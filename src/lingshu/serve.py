"""局域网网关：安卓 App / 桌面 Web UI 配对电脑上的灵枢 Agent。"""

from __future__ import annotations

import json
import mimetypes
import secrets
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from lingshu.attachments import is_valid_attachment_id, load_attachment, store_attachment
from lingshu.hub import LingshuHub, PairLockedError, local_ipv4
from lingshu.resources import get_desktop_ui_dir

_MAX_BODY = 1_000_000
_MAX_ATTACHMENT_BODY = 15_000_000
_UI_COOKIE = "lingshu_ui"
_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}


class BodyTooLarge(Exception):
    pass


class LingshuHTTPServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, addr: tuple[str, int], hub: LingshuHub) -> None:
        super().__init__(addr, Handler)
        self.hub = hub
        self.listen_port = addr[1]
        self.listen_host = addr[0]
        # 桌面 UI 会话门禁：只有拿到 /app/ 下发的 cookie 才能 bootstrap
        self.ui_session = secrets.token_urlsafe(24)


class Handler(BaseHTTPRequestHandler):
    server: LingshuHTTPServer

    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def do_OPTIONS(self) -> None:
        # 同伴协议不依赖浏览器 CORS；不返回 Access-Control-Allow-Origin: *
        self._send(204, b"", extra={"Access-Control-Allow-Methods": "GET, POST, PATCH, DELETE, OPTIONS"}, cors=False)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        raw_path = parsed.path or "/"
        path = raw_path.rstrip("/") or "/"
        qs = parse_qs(parsed.query)
        hub = self.server.hub

        if path == "/":
            self._redirect("/app/")
            return
        if path == "/favicon.ico":
            self._send(204, b"", cors=False)
            return
        if path == "/app" and not raw_path.endswith("/"):
            self._redirect("/app/")
            return
        if path == "/app" or path.startswith("/app/"):
            self._serve_desktop(raw_path)
            return

        if path in {"/v1/hello"}:
            self._json(
                200,
                {
                    "brand": "灵枢",
                    "product": "lingshu",
                    "mode": "companion",
                    "pair": "/v1/pair",
                    "desktop": "/app/",
                    "hint": "用电脑上打印的 6 位邀请码配对；每台手机会拿到独立口令。桌面界面见 /app/",
                },
                auth=False,
            )
            return
        if path == "/v1/pair":
            self._json(405, {"error": "请用 POST"}, auth=False)
            return
        if path == "/v1/desktop/bootstrap":
            ok, err = self._desktop_bootstrap_allowed()
            if not ok:
                self._json(403, {"error": err}, auth=False, cors=False)
                return
            self._json(200, hub.desktop_bootstrap(), auth=False, cors=False)
            return

        # 附件缩略图：<img> 无法带自定义头，允许本机 UI cookie 或常规口令
        if path.startswith("/v1/attachments/"):
            if not self._authorized_for_attachment():
                return
            aid = path.split("/")[3]
            if not is_valid_attachment_id(aid):
                self._json(400, {"error": "附件 id 无效"})
                return
            try:
                meta, data = load_attachment(aid)
            except FileNotFoundError:
                self._json(404, {"error": "附件不存在"})
                return
            except ValueError as exc:
                self._json(400, {"error": str(exc)})
                return
            mime = str(meta.get("mime") or "application/octet-stream")
            self._send(
                200,
                data,
                extra={
                    "Content-Type": mime,
                    "Cache-Control": "private, max-age=3600",
                },
            )
            return

        if not self._authorized():
            return

        if path == "/v1/status":
            payload = hub.status()
            payload["port"] = self.server.listen_port
            self._json(200, payload)
            return
        if path == "/v1/connection":
            self._json(
                200,
                hub.connection_info(
                    port=self.server.listen_port,
                    bind_host=self.server.listen_host,
                ),
            )
            return
        if path == "/v1/threads":
            self._json(200, {"threads": hub.list_threads()})
            return
        if path == "/v1/threads/stream":
            # 必须在 /v1/threads/{id}/... 之前匹配，避免 tid="stream"
            self._sse_threads_stream(hub)
            return
        if path == "/v1/workspace/diff":
            scope = (qs.get("scope") or ["unstaged"])[0]
            payload = hub.workspace_diff(scope=str(scope or "unstaged"))
            blob = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self._send(
                200,
                blob,
                extra={
                    "Content-Type": "application/json; charset=utf-8",
                    "Cache-Control": "no-store",
                },
            )
            return
        if path == "/v1/projects":
            self._json(200, hub.list_projects())
            return
        if path == "/v1/workspace/files":
            rel = (qs.get("path") or [""])[0]
            query = (qs.get("q") or [""])[0]
            try:
                self._json(200, hub.list_workspace_files(path=str(rel or ""), q=str(query or "")))
            except FileNotFoundError as exc:
                self._json(404, {"error": str(exc)})
            except ValueError as exc:
                self._json(400, {"error": str(exc)})
            return
        if path == "/v1/workspace/file":
            rel = (qs.get("path") or [""])[0]
            if not str(rel or "").strip():
                self._json(400, {"error": "缺少 path"})
                return
            try:
                self._json(200, hub.read_workspace_file(str(rel)))
            except FileNotFoundError as exc:
                self._json(404, {"error": str(exc)})
            except ValueError as exc:
                self._json(400, {"error": str(exc)})
            return
        if path.startswith("/v1/threads/") and path.endswith("/sidechat/events"):
            tid = path.split("/")[3]
            raw_after = (qs.get("after") or ["0"])[0]
            try:
                after = int(raw_after or 0)
            except (TypeError, ValueError):
                self._json(400, {"error": "after 必须是整数"})
                return
            payload = hub.wait_sidechat_events(tid, after)
            if payload is None:
                self._json(404, {"error": "会话不存在"})
                return
            self._json(200, payload)
            return
        if path.startswith("/v1/threads/") and path.endswith("/sidechat"):
            tid = path.split("/")[3]
            data = hub.get_sidechat(tid)
            if data is None:
                self._json(404, {"error": "会话不存在"})
                return
            self._json(200, data)
            return
        if path.startswith("/v1/threads/") and path.endswith("/events"):
            tid = path.split("/")[3]
            raw_after = (qs.get("after") or ["0"])[0]
            try:
                after = int(raw_after or 0)
            except (TypeError, ValueError):
                self._json(400, {"error": "after 必须是整数"})
                return
            payload = hub.wait_events(tid, after)
            if payload is None:
                self._json(404, {"error": "会话不存在"})
                return
            self._json(200, payload)
            return
        if path.startswith("/v1/threads/"):
            tid = path.split("/")[3]
            data = hub.get_thread(tid)
            if data is None:
                self._json(404, {"error": "会话不存在"})
                return
            self._json(200, data)
            return
        self._json(404, {"error": "未知接口"})

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        # 仅附件上传放宽到约 15MB；其余接口仍 1MB
        max_body = _MAX_ATTACHMENT_BODY if path == "/v1/attachments" else _MAX_BODY
        try:
            body = self._read_json(max_body=max_body)
        except BodyTooLarge:
            self._json(413, {"error": "请求体过大"}, auth=False)
            return
        hub = self.server.hub
        if path == "/v1/pair":
            try:
                invite = str(body.get("invite") or body.get("code") or "")
                name = str(body.get("name") or "")
                source = self.client_address[0] if self.client_address else "unknown"
                self._json(201, hub.pair_device(invite, name, source=source), auth=False)
            except PairLockedError as exc:
                self._json(429, {"error": str(exc)}, auth=False)
            except ValueError as exc:
                self._json(401, {"error": str(exc)}, auth=False)
            return
        if not self._authorized():
            return
        try:
            if path == "/v1/attachments":
                name = str(body.get("name") or "file")
                mime = str(body.get("mime") or "application/octet-stream")
                data_b64 = str(body.get("data_b64") or "")
                if not data_b64:
                    self._json(400, {"error": "缺少 data_b64"})
                    return
                meta = store_attachment(name=name, mime=mime, data_b64=data_b64)
                self._json(201, meta)
                return
            if path == "/v1/threads":
                title = str(body.get("title") or "")
                self._json(201, hub.create_thread(title))
                return
            if path.startswith("/v1/threads/") and path.endswith("/sidechat/messages"):
                tid = path.split("/")[3]
                text = str(body.get("text") or body.get("content") or "")
                self._json(202, hub.post_sidechat(tid, text))
                return
            if path.startswith("/v1/threads/") and path.endswith("/sidechat/clear"):
                tid = path.split("/")[3]
                self._json(200, hub.clear_sidechat(tid))
                return
            if path.startswith("/v1/threads/") and path.endswith("/messages"):
                tid = path.split("/")[3]
                text = str(body.get("text") or body.get("content") or "")
                self._json(
                    202,
                    hub.post_message(
                        tid,
                        text,
                        attachments=body.get("attachments"),
                        workspace_paths=body.get("workspace_paths"),
                    ),
                )
                return
            if path.startswith("/v1/threads/") and path.endswith("/interrupt"):
                tid = path.split("/")[3]
                self._json(200, hub.interrupt_thread(tid))
                return
            if "/queue/" in path and path.endswith("/steer") and path.startswith("/v1/threads/"):
                parts = path.split("/")
                # /v1/threads/{tid}/queue/{qid}/steer
                tid, qid = parts[3], parts[5]
                self._json(200, hub.steer_queue_item(tid, qid))
                return
            if path == "/v1/workspace/git":
                action = str(body.get("action") or "").strip()
                paths = body.get("paths") or []
                if not isinstance(paths, list):
                    self._json(400, {"error": "paths 必须是数组"})
                    return
                hunk = body.get("hunk")
                hunk_s = str(hunk) if isinstance(hunk, str) else None
                self._json(
                    200,
                    hub.workspace_git(
                        action=action,
                        paths=[str(p) for p in paths],
                        hunk=hunk_s,
                    ),
                )
                return
            if path.startswith("/v1/approvals/"):
                aid = path.split("/")[3]
                if "allow" not in body:
                    self._json(400, {"error": "缺少 allow 字段（必须是 JSON 布尔）"})
                    return
                allow = body["allow"]
                if not isinstance(allow, bool):
                    self._json(400, {"error": "allow 必须是 JSON 布尔 true/false"})
                    return
                self._json(200, hub.resolve_approval(aid, allow))
                return
            if path == "/v1/projects":
                workdir = str(body.get("path") or body.get("workdir") or "").strip()
                if not workdir:
                    self._json(400, {"error": "缺少 path/workdir"})
                    return
                # 添加并切换到该项目（桌面端）
                token = self._extract_token()
                from_desktop = self.server.hub.is_desktop_token(token or "")
                self.server.hub.set_workdir(workdir, from_desktop=from_desktop)
                self._json(200, hub.list_projects())
                return
            if path == "/v1/workspace/terminal":
                command = str(body.get("command") or "").strip()
                self._json(200, hub.run_terminal(command))
                return
        except KeyError:
            self._json(404, {"error": "对象不存在"})
            return
        except (ValueError, RuntimeError) as exc:
            self._json(400, {"error": str(exc)})
            return
        self._json(404, {"error": "未知接口"})

    def do_PATCH(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        token = self._extract_token()
        if not token or not self.server.hub.check_token(token):
            self._json(401, {"error": "配对口令无效"}, auth=False)
            return
        try:
            body = self._read_json()
        except BodyTooLarge:
            self._json(413, {"error": "请求体过大"})
            return
        if path == "/v1/settings":
            try:
                if "model" in body:
                    model = body.get("model")
                    if not isinstance(model, str):
                        self._json(400, {"error": "model 必须是字符串"})
                        return
                    # 空字符串也拒绝（不再静默忽略）
                    self.server.hub.set_model(model)
                if "workdir" in body:
                    workdir = body.get("workdir")
                    if not isinstance(workdir, str):
                        self._json(400, {"error": "workdir 必须是字符串"})
                        return
                    if not workdir.strip():
                        self._json(400, {"error": "workdir 不能为空"})
                        return
                    from_desktop = self.server.hub.is_desktop_token(token)
                    self.server.hub.set_workdir(workdir, from_desktop=from_desktop)
                if "auto_approve" in body:
                    flag = body.get("auto_approve")
                    if not isinstance(flag, bool):
                        self._json(400, {"error": "auto_approve 必须是 JSON 布尔"})
                        return
                    self.server.hub.set_auto_approve(flag)
                if "approval_mode" in body:
                    mode = body.get("approval_mode")
                    if not isinstance(mode, str):
                        self._json(400, {"error": "approval_mode 必须是字符串"})
                        return
                    self.server.hub.set_approval_mode(mode)
                if "reasoning_effort" in body:
                    effort = body.get("reasoning_effort")
                    if not isinstance(effort, str):
                        self._json(400, {"error": "reasoning_effort 必须是字符串"})
                        return
                    self.server.hub.set_reasoning_effort(effort)
                if "theme" in body:
                    theme = body.get("theme")
                    if not isinstance(theme, str):
                        self._json(400, {"error": "theme 必须是字符串"})
                        return
                    self.server.hub.set_theme(theme)
                if "base_url" in body:
                    base_url = body.get("base_url")
                    if not isinstance(base_url, str) or not base_url.strip():
                        self._json(400, {"error": "base_url 必须是非空字符串"})
                        return
                    self.server.hub.settings.base_url = base_url.strip().rstrip("/")
                if "api_key" in body:
                    api_key = body.get("api_key")
                    if not isinstance(api_key, str) or not api_key.strip():
                        self._json(400, {"error": "api_key 必须是非空字符串"})
                        return
                    self.server.hub.settings.api_key = api_key.strip()
                self._json(200, self.server.hub.status())
            except ValueError as exc:
                self._json(400, {"error": str(exc)})
            return
        if path.startswith("/v1/threads/") and "/queue/" in path:
            parts = path.split("/")
            # /v1/threads/{tid}/queue/{qid}
            if len(parts) >= 6:
                tid, qid = parts[3], parts[5]
                try:
                    if "text" not in body or not isinstance(body.get("text"), str):
                        self._json(400, {"error": "缺少 text 字符串"})
                        return
                    self._json(200, self.server.hub.update_queue_item(tid, qid, text=body["text"]))
                except KeyError:
                    self._json(404, {"error": "对象不存在"})
                return
        if path.startswith("/v1/threads/"):
            tid = path.split("/")[3]
            fields = {}
            for key in ("title", "pinned", "archived", "unread", "draft"):
                if key in body:
                    fields[key] = body.get(key)
            try:
                self._json(200, self.server.hub.update_thread(tid, **fields))
            except KeyError:
                self._json(404, {"error": "会话不存在"})
            except ValueError as exc:
                self._json(400, {"error": str(exc)})
            return
        self._json(404, {"error": "未知接口"})

    def do_DELETE(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        token = self._extract_token()
        if not token or not self.server.hub.check_token(token):
            self._json(401, {"error": "配对口令无效"}, auth=False)
            return
        if path.startswith("/v1/threads/") and "/queue/" in path:
            parts = path.split("/")
            if len(parts) >= 6:
                tid, qid = parts[3], parts[5]
                try:
                    self._json(200, self.server.hub.delete_queue_item(tid, qid))
                except KeyError:
                    self._json(404, {"error": "对象不存在"})
                return
        self._json(404, {"error": "未知接口"})

    def _serve_desktop(self, request_path: str) -> None:
        rel = request_path[len("/app") :].lstrip("/") or "index.html"
        if ".." in rel or rel.startswith("/"):
            self._json(404, {"error": "文件不存在"}, auth=False, cors=False)
            return
        # 运行时解析：可编辑安装与 PyInstaller 冻结包共用 get_desktop_ui_dir()
        ui_root = get_desktop_ui_dir()
        target = (ui_root / rel).resolve()
        root = ui_root.resolve()
        if not str(target).startswith(str(root)) or not target.is_file():
            self._json(404, {"error": "文件不存在"}, auth=False, cors=False)
            return
        mime, _ = mimetypes.guess_type(str(target))
        data = target.read_bytes()
        # 下发 UI 会话 cookie，供 bootstrap 校验（SameSite=Strict 防跨站带上）
        cookie = (
            f"{_UI_COOKIE}={self.server.ui_session}; Path=/; HttpOnly; SameSite=Strict"
        )
        self._send(
            200,
            data,
            extra={
                "Content-Type": mime or "application/octet-stream",
                "Cache-Control": "no-cache",
                "Set-Cookie": cookie,
            },
            cors=False,
        )

    def _is_localhost(self) -> bool:
        host = (self.client_address[0] or "").lower()
        return host in {"127.0.0.1", "::1", "::ffff:127.0.0.1", "localhost"}

    def _host_is_local(self) -> bool:
        raw = (self.headers.get("Host") or "").strip().lower()
        if not raw:
            return False
        # 去掉端口
        if raw.startswith("["):
            # [::1]:port
            end = raw.find("]")
            host = raw[: end + 1] if end >= 0 else raw
        else:
            host = raw.split(":", 1)[0]
        return host in _LOCAL_HOSTS

    def _cookie_value(self, name: str) -> str:
        raw = self.headers.get("Cookie") or ""
        jar = SimpleCookie()
        try:
            jar.load(raw)
        except Exception:
            return ""
        morsel = jar.get(name)
        return morsel.value if morsel else ""

    def _desktop_bootstrap_allowed(self) -> tuple[bool, str]:
        """仅桌面界面自身可取口令：本机 + 合法 Host + UI cookie + 非跨站。"""
        if not self._is_localhost():
            return False, "仅本机可获取桌面口令"
        if not self._host_is_local():
            return False, "Host 无效"
        cookie = self._cookie_value(_UI_COOKIE)
        if not cookie or not secrets.compare_digest(cookie, self.server.ui_session):
            return False, "缺少桌面界面凭证，请从 /app/ 打开"
        origin = (self.headers.get("Origin") or "").strip()
        if origin:
            try:
                parsed = urlparse(origin)
                oh = (parsed.hostname or "").lower()
                scheme = (parsed.scheme or "").lower()
            except Exception:
                return False, "跨源请求被拒绝"
            # 仅接受浏览器同源场景下的 http/https；ftp/file/ws 等直接拒绝
            if scheme not in {"http", "https"}:
                return False, "跨源请求被拒绝"
            if oh not in _LOCAL_HOSTS and oh != "localhost":
                return False, "跨源请求被拒绝"
            # Origin 端口必须与本服务一致；无端口时按协议默认端口（http=80 / https=443）
            op = parsed.port
            if op is None:
                if scheme == "https":
                    op = 443
                else:
                    op = 80
            if op != self.server.listen_port:
                return False, "跨源请求被拒绝"
        site = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
        if site and site not in {"same-origin", "none", "same-site"}:
            # same-site 仍可能跨端口；上面 Origin 已拦不同端口
            if site == "cross-site":
                return False, "跨源请求被拒绝"
        return True, ""

    def _extract_token(self) -> str:
        header = self.headers.get("Authorization") or ""
        token = ""
        if header.lower().startswith("bearer "):
            token = header[7:].strip()
        if not token:
            token = self.headers.get("X-Lingshu-Token") or ""
        return token

    def _authorized(self) -> bool:
        token = self._extract_token()
        if self.server.hub.check_token(token):
            return True
        self._json(401, {"error": "配对口令无效"}, auth=False)
        return False

    def _authorized_for_attachment(self) -> bool:
        """附件 GET：常规口令，或本机桌面 UI cookie（供 <img> 缩略图）。"""
        token = self._extract_token()
        if token and self.server.hub.check_token(token):
            return True
        if self._is_localhost():
            cookie = self._cookie_value(_UI_COOKIE)
            if cookie and secrets.compare_digest(cookie, self.server.ui_session):
                return True
        self._json(401, {"error": "配对口令无效"}, auth=False)
        return False

    def _read_json(self, *, max_body: int | None = None) -> dict[str, Any]:
        limit = _MAX_BODY if max_body is None else int(max_body)
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return {}
        if length <= 0:
            return {}
        if length > limit:
            raise BodyTooLarge
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            return {}
        return data if isinstance(data, dict) else {}

    def _json(
        self,
        code: int,
        payload: dict[str, Any],
        *,
        auth: bool = True,
        cors: bool = False,
    ) -> None:
        blob = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        extra = {"Content-Type": "application/json; charset=utf-8"}
        if not auth:
            extra["Access-Control-Allow-Headers"] = "Authorization, Content-Type, X-Lingshu-Token"
        self._send(code, blob, extra=extra, cors=cors)

    def _redirect(self, location: str) -> None:
        try:
            self.send_response(302)
            self.send_header("Location", location)
            self.send_header("Content-Length", "0")
            self.end_headers()
        except (BrokenPipeError, ConnectionResetError):
            return

    def _send(
        self,
        code: int,
        body: bytes,
        extra: dict[str, str] | None = None,
        *,
        cors: bool = False,
    ) -> None:
        try:
            self.send_response(code)
            # 默认不返回 *；仅显式 cors=True 时开放（当前同伴协议不需要）
            if cors:
                self.send_header("Access-Control-Allow-Origin", "*")
            for key, value in (extra or {}).items():
                self.send_header(key, value)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if body:
                self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            # 长轮询客户端断开时避免堆栈噪音
            return

    def _sse_write(
        self,
        event: str | None = None,
        data: dict[str, Any] | None = None,
        *,
        comment: str | None = None,
    ) -> None:
        chunks: list[str] = []
        if comment is not None:
            chunks.append(f": {comment}\n\n")
        else:
            if event:
                chunks.append(f"event: {event}\n")
            blob = json.dumps(data or {}, ensure_ascii=False)
            chunks.append(f"data: {blob}\n\n")
        self.wfile.write("".join(chunks).encode("utf-8"))
        self.wfile.flush()

    def _sse_threads_stream(self, hub: Any) -> None:
        """全局会话状态 SSE：snapshot + thread_status + keepalive 注释。"""
        import queue as _queue
        import time as _time

        sub = hub.subscribe_thread_status()
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache, no-transform")
            self.send_header("Connection", "keep-alive")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()
            self._sse_write("snapshot", {"threads": hub.list_threads()})
            last_ka = _time.monotonic()
            while not sub.closed:
                try:
                    item = sub.queue.get(timeout=1.0)
                except _queue.Empty:
                    item = None
                if item is None:
                    if sub.closed:
                        break
                else:
                    self._sse_write("thread_status", item)
                now = _time.monotonic()
                if now - last_ka >= 15.0:
                    self._sse_write(comment="keepalive")
                    last_ka = now
        except (BrokenPipeError, ConnectionResetError, OSError):
            return
        finally:
            hub.unsubscribe_thread_status(sub)


def create_server(hub: LingshuHub, *, host: str = "0.0.0.0", port: int = 17820) -> LingshuHTTPServer:
    return LingshuHTTPServer((host, port), hub)


def serve_forever(hub: LingshuHub, *, host: str = "0.0.0.0", port: int = 17820) -> None:
    from lingshu.ssl_trust import configure_system_truststore

    # 同伴服务启动时注入 OS 信任库，便于 LLM / 外连 HTTPS 识别企业根 CA
    configure_system_truststore()
    httpd = create_server(hub, host=host, port=port)
    actual_port = httpd.server_address[1]
    httpd.listen_port = actual_port
    display = local_ipv4() if host in {"0.0.0.0", "::"} else host
    model_label = hub.settings.model
    if hub.mock:
        model_label = f"{model_label}（mock）"
    print("灵枢同伴服务已启动（免注册：邀请码配对，每台手机独立口令）")
    print(f"  电脑地址    {display}:{actual_port}")
    print(f"  邀请码      {hub.invite}")
    print(f"  已配对手机  {len(hub.pairing.devices)} 台")
    print(f"  工作目录    {hub.settings.workdir}")
    print(f"  模型        {model_label}")
    print(f"  桌面界面    http://127.0.0.1:{actual_port}/app/")
    print("办公室网往往隔离设备。插着 USB 时另开一个窗口运行：  lingshu phone-link")
    print(f"App 里扫码或填 127.0.0.1 / {actual_port} / 邀请码。多人使用：把邀请码给对方，各自配对即可。")
    print("按 Ctrl+C 停止。")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止同伴服务。")
    finally:
        httpd.server_close()
