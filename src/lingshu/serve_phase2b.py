"""Phase 2B HTTP 路由：定时任务 / 目标 / 浏览器 / 语音 / 自动审查设置。"""

from __future__ import annotations

from typing import Any
from urllib.parse import unquote


def _parts(path: str) -> list[str]:
    return [unquote(p) for p in (path or "").split("/")]


def _tid(path: str) -> str:
    parts = _parts(path)
    return parts[3] if len(parts) > 3 else ""


def _auto_id(path: str) -> str:
    parts = _parts(path)
    # /v1/automations/{id}/...
    return parts[3] if len(parts) > 3 else ""


def _triage_id(path: str) -> str:
    parts = _parts(path)
    # /v1/automations/triage/{id}
    return parts[4] if len(parts) > 4 else ""


def handle_get(handler: Any, path: str, qs: dict[str, list[str]]) -> bool:
    hub = handler.server.hub
    if path == "/v1/automations":
        handler._json(200, hub.list_automations())
        return True
    if path == "/v1/automations/triage":
        unread = (qs.get("unread") or ["0"])[0] in {"1", "true", "yes"}
        handler._json(200, hub.list_triage(unread_only=unread))
        return True
    if path.startswith("/v1/automations/") and path.endswith("/runs"):
        aid = _auto_id(path)
        try:
            handler._json(200, hub.list_automation_runs(aid))
        except KeyError:
            handler._json(404, {"error": "定时任务不存在"})
        return True
    if path.startswith("/v1/threads/") and path.endswith("/goal"):
        tid = _tid(path)
        try:
            handler._json(200, hub.get_goal(tid))
        except KeyError:
            handler._json(404, {"error": "会话不存在"})
        return True
    if path == "/v1/browser/settings":
        handler._json(200, hub.get_browser_settings())
        return True
    if path == "/v1/browser/probe":
        handler._json(200, hub.browser_probe())
        return True
    if path == "/v1/browser/check":
        url = (qs.get("url") or [""])[0]
        handler._json(200, hub.browser_check_url(str(url or ""), for_preview=True))
        return True
    if path == "/v1/voice/settings":
        handler._json(200, hub.get_voice_settings())
        return True
    return False


def handle_post(handler: Any, path: str, body: dict[str, Any]) -> bool:
    hub = handler.server.hub
    if path == "/v1/automations":
        try:
            handler._json(200, hub.upsert_automation(body or {}))
        except ValueError as exc:
            handler._json(400, {"error": str(exc)})
        return True
    if path.startswith("/v1/automations/") and path.endswith("/run"):
        aid = _auto_id(path)
        try:
            handler._json(200, hub.run_automation_once(aid))
        except KeyError:
            handler._json(404, {"error": "定时任务不存在"})
        return True
    if path.startswith("/v1/automations/") and path.endswith("/enabled"):
        aid = _auto_id(path)
        enabled = bool((body or {}).get("enabled", True))
        try:
            handler._json(200, hub.set_automation_enabled(aid, enabled))
        except KeyError:
            handler._json(404, {"error": "定时任务不存在"})
        return True
    if path.startswith("/v1/automations/triage/") and path.count("/") >= 4:
        item_id = _triage_id(path)
        status = str((body or {}).get("status") or "read")
        try:
            handler._json(200, hub.mark_triage(item_id, status=status))
        except KeyError:
            handler._json(404, {"error": "收件箱条目不存在"})
        except ValueError as exc:
            handler._json(400, {"error": str(exc)})
        return True
    if path.startswith("/v1/threads/") and path.endswith("/goal"):
        tid = _tid(path)
        try:
            handler._json(
                200,
                hub.set_goal(
                    tid,
                    description=str((body or {}).get("description") or ""),
                    acceptance=str((body or {}).get("acceptance") or ""),
                    max_rounds=(body or {}).get("max_rounds", 5),
                ),
            )
        except KeyError:
            handler._json(404, {"error": "会话不存在"})
        except ValueError as exc:
            handler._json(400, {"error": str(exc)})
        return True
    if path.startswith("/v1/threads/") and path.endswith("/goal/action"):
        tid = _tid(path)
        action = str((body or {}).get("action") or "")
        try:
            handler._json(
                200,
                hub.goal_action(
                    tid,
                    action,
                    description=(body or {}).get("description"),
                    acceptance=(body or {}).get("acceptance"),
                    max_rounds=(body or {}).get("max_rounds"),
                ),
            )
        except KeyError:
            handler._json(404, {"error": "会话不存在"})
        except ValueError as exc:
            handler._json(400, {"error": str(exc)})
        return True
    if path == "/v1/browser/disconnect":
        handler._json(200, hub.browser_disconnect())
        return True
    if path == "/v1/browser/fetch":
        url = str((body or {}).get("url") or "")
        handler._json(200, hub.browser_fetch(url))
        return True
    if path == "/v1/voice/transcribe":
        audio_b64 = str((body or {}).get("audio_base64") or "")
        filename = str((body or {}).get("filename") or "audio.webm")
        if not audio_b64:
            handler._json(400, {"error": "audio_base64 不能为空"})
            return True
        try:
            handler._json(200, hub.transcribe_audio(audio_b64=audio_b64, filename=filename))
        except Exception as exc:  # noqa: BLE001
            handler._json(400, {"error": str(exc)})
        return True
    return False


def handle_patch(handler: Any, path: str, body: dict[str, Any]) -> bool:
    hub = handler.server.hub
    if path == "/v1/automations" or (
        path.startswith("/v1/automations/") and path.count("/") == 3 and not path.endswith("/runs")
    ):
        data = dict(body or {})
        if path.count("/") == 3:
            data["id"] = _auto_id(path)
        try:
            handler._json(200, hub.upsert_automation(data))
        except ValueError as exc:
            handler._json(400, {"error": str(exc)})
        except KeyError:
            handler._json(404, {"error": "定时任务不存在"})
        return True
    if path == "/v1/browser/settings":
        handler._json(200, hub.update_browser_settings(body or {}))
        return True
    if path == "/v1/voice/settings":
        try:
            handler._json(200, hub.update_voice_settings(body or {}))
        except ValueError as exc:
            handler._json(400, {"error": str(exc)})
        return True
    if path == "/v1/settings":
        # 允许在通用 settings patch 中附带 auto_review_rules / voice / browser
        changed = False
        if "auto_review_rules" in (body or {}):
            hub.set_auto_review_rules(str(body.get("auto_review_rules") or ""))
            changed = True
        if "voice" in (body or {}) and isinstance(body.get("voice"), dict):
            hub.update_voice_settings(body["voice"])
            changed = True
        if "browser" in (body or {}) and isinstance(body.get("browser"), dict):
            hub.update_browser_settings(body["browser"])
            changed = True
        if changed:
            # 不独占 /v1/settings：返回 False 让主 handler 继续处理其它字段
            return False
    return False


def handle_delete(handler: Any, path: str, qs: dict[str, list[str]]) -> bool:
    hub = handler.server.hub
    if path.startswith("/v1/automations/") and path.count("/") == 3:
        aid = _auto_id(path)
        try:
            handler._json(200, hub.delete_automation(aid))
        except KeyError:
            handler._json(404, {"error": "定时任务不存在"})
        return True
    return False
