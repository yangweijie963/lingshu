"""Phase 2B：挂到 LingshuHub 的定时任务 / 目标 / 浏览器 / 语音 / 帮我批准。"""

from __future__ import annotations

import base64
import threading
import time
import uuid
from pathlib import Path
from typing import Any, TYPE_CHECKING

from lingshu import auto_review, automations, browser, goals, voice
from lingshu.auto_review import ReviewDecision
from lingshu.llm import LLMError, OpenAICompatClient
from lingshu.redact import redact_text
from lingshu.tools import browser_tools

if TYPE_CHECKING:
    from lingshu.hub import LingshuHub, ThreadState


def goal_persist_fields(state: "ThreadState") -> dict[str, Any]:
    g = getattr(state, "goal", None)
    return {"goal": g.as_dict() if g is not None else None}


def apply_goal_loaded(state: "ThreadState", item: dict[str, Any]) -> None:
    state.goal = goals.GoalState.from_dict(item.get("goal") if isinstance(item, dict) else None)


def enrich_goal_summary(state: "ThreadState", summary: dict[str, Any]) -> dict[str, Any]:
    g = getattr(state, "goal", None)
    summary["goal"] = g.as_dict() if g is not None else None
    return summary


class Phase2BMixin:
    """混入 LingshuHub。"""

    def _init_phase2b(self) -> None:
        home = Path(self.pairing.path).parent  # type: ignore[attr-defined]
        self.automation_store = automations.AutomationStore(path=home / "automations.json")
        self.browser_policy = browser.BrowserPolicy(path=home / "browser.json")
        self.voice_store = voice.VoiceStore(path=home / "voice.json")
        self.auto_review_rules = ""
        self.auto_review_timeout = auto_review.DEFAULT_TIMEOUT_SEC
        self._browser_cdp: browser.CdpSession | None = None
        self._load_phase2b_prefs()
        self._automation_scheduler = automations.AutomationScheduler(
            self.automation_store,
            on_run=self._run_automation_task,
            interval_sec=15.0,
        )
        self._automation_scheduler.start()
        if self.browser_policy.settings.attached:
            self._browser_cdp = browser.CdpSession(self.browser_policy.settings.cdp_endpoint)

    def _load_phase2b_prefs(self) -> None:
        path = self.ui_prefs_path  # type: ignore[attr-defined]
        if not path.is_file():
            return
        try:
            import json

            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        self.auto_review_rules = str(data.get("auto_review_rules") or "")
        try:
            self.auto_review_timeout = float(
                data.get("auto_review_timeout") or auto_review.DEFAULT_TIMEOUT_SEC
            )
        except (TypeError, ValueError):
            self.auto_review_timeout = auto_review.DEFAULT_TIMEOUT_SEC
        mode = str(data.get("approval_mode") or "").strip()
        if mode in {"ask", "approve_for_me", "full"}:
            self.approval_mode = mode  # type: ignore[attr-defined]

    def _persist_phase2b_prefs_fields(self) -> dict[str, Any]:
        return {
            "auto_review_rules": self.auto_review_rules or "",
            "auto_review_timeout": float(self.auto_review_timeout or auto_review.DEFAULT_TIMEOUT_SEC),
            "approval_mode": getattr(self, "approval_mode", "ask"),
        }

    # --- status enrichment ---
    def phase2b_status_fields(self) -> dict[str, Any]:
        return {
            "auto_review_rules": self.auto_review_rules or "",
            "browser": self.browser_policy.settings.as_dict(),
            "voice": self.voice_store.settings.public_dict(),
            "automations_unread": len(self.automation_store.list_triage(unread_only=True)),
        }

    # --- automations ---
    def list_automations(self) -> dict[str, Any]:
        return {"tasks": self.automation_store.list_tasks()}

    def upsert_automation(self, data: dict[str, Any]) -> dict[str, Any]:
        task = self.automation_store.upsert(data)
        return task.as_dict()

    def delete_automation(self, task_id: str) -> dict[str, Any]:
        ok = self.automation_store.delete(task_id)
        if not ok:
            raise KeyError(task_id)
        return {"ok": True, "id": task_id}

    def set_automation_enabled(self, task_id: str, enabled: bool) -> dict[str, Any]:
        return self.automation_store.set_enabled(task_id, enabled).as_dict()

    def list_automation_runs(self, task_id: str) -> dict[str, Any]:
        if self.automation_store.get(task_id) is None:
            raise KeyError(task_id)
        return {"runs": self.automation_store.list_runs(task_id)}

    def list_triage(self, *, unread_only: bool = False) -> dict[str, Any]:
        return {"items": self.automation_store.list_triage(unread_only=unread_only)}

    def mark_triage(self, item_id: str, *, status: str) -> dict[str, Any]:
        return self.automation_store.mark_triage(item_id, status=status).as_dict()

    def run_automation_once(self, task_id: str) -> dict[str, Any]:
        task = self.automation_store.get(task_id)
        if task is None:
            raise KeyError(task_id)
        threading.Thread(
            target=self._run_automation_task,
            args=(task,),
            daemon=True,
            name=f"automation-{task_id}",
        ).start()
        return {"ok": True, "id": task_id, "started": True}

    def _run_automation_task(self, task: automations.AutomationTask) -> None:
        thread_id = ""
        summary = ""
        failed = False
        try:
            if task.kind == "thread" and task.thread_id:
                thread_id = task.thread_id
                state = self._get(thread_id)  # type: ignore[attr-defined]
                if state is None:
                    raise ValueError(f"绑定会话不存在：{thread_id}")
                prompt = task.prompt or f"定时唤醒：请继续处理会话任务（{task.name}）"
                self.post_message(thread_id, prompt)  # type: ignore[attr-defined]
                # 等待会话回到 idle/error（最多 10 分钟）
                deadline = time.time() + 600
                while time.time() < deadline:
                    st = self._get(thread_id)  # type: ignore[attr-defined]
                    if st is None:
                        break
                    with st.lock:
                        status = st.status
                    if status in {"idle", "error"}:
                        failed = status == "error"
                        break
                    time.sleep(0.5)
                summary = self._last_assistant_text(thread_id) or "会话定时运行完成"
            else:
                mode = "worktree" if task.env == "worktree" else "local"
                title = f"定时 · {task.name}"
                created = self.create_thread(title=title, mode=mode)  # type: ignore[attr-defined]
                thread_id = str(created.get("id") or "")
                if task.project_path:
                    try:
                        # 仅 standalone 新会话切换目录（桌面权限）
                        state = self._get(thread_id)  # type: ignore[attr-defined]
                        if state is not None:
                            state.workdir = str(Path(task.project_path).expanduser().resolve())
                    except OSError:
                        pass
                prompt = task.prompt or f"执行定时任务：{task.name}"
                if task.model:
                    # 临时提示模型偏好（不改全局）
                    prompt = f"[模型偏好: {task.model}]\n{prompt}"
                self.post_message(thread_id, prompt)  # type: ignore[attr-defined]
                deadline = time.time() + 600
                while time.time() < deadline:
                    st = self._get(thread_id)  # type: ignore[attr-defined]
                    if st is None:
                        break
                    with st.lock:
                        status = st.status
                    if status in {"idle", "error"}:
                        failed = status == "error"
                        break
                    time.sleep(0.5)
                summary = self._last_assistant_text(thread_id) or "独立定时运行完成"
        except Exception as exc:  # noqa: BLE001
            failed = True
            summary = redact_text(str(exc))[:400]
            if not thread_id:
                try:
                    created = self.create_thread(title=f"定时失败 · {task.name}")  # type: ignore[attr-defined]
                    thread_id = str(created.get("id") or "")
                except Exception:
                    thread_id = ""

        run, triage = self.automation_store.record_run_result(
            task, thread_id=thread_id, summary=summary, failed=failed
        )
        # 有发现或失败 → 通知（复用全局 status SSE / 活动）
        if triage is not None and triage.status == "unread":
            self._notify_automation_triage(task, triage, thread_id=thread_id)

    def _last_assistant_text(self, tid: str) -> str:
        state = self._get(tid)  # type: ignore[attr-defined]
        if state is None:
            return ""
        with state.lock:
            events = list(state.events)
        for ev in reversed(events):
            if ev.kind == "assistant":
                return str((ev.payload or {}).get("text") or "")
        return ""

    def _notify_automation_triage(self, task: automations.AutomationTask, triage, *, thread_id: str) -> None:
        # 推一条全局可观察事件：复用 thread status 通道上的 notice（若有会话）
        state = self._get(thread_id) if thread_id else None  # type: ignore[attr-defined]
        payload = {
            "automation_id": task.id,
            "triage_id": triage.id,
            "name": task.name,
            "summary": triage.summary,
            "failed": triage.failed,
            "thread_id": thread_id,
        }
        if state is not None:
            self._push(state, "automation_triage", payload)  # type: ignore[attr-defined]
            with state.lock:
                state.unread = True
            self._persist_threads()  # type: ignore[attr-defined]
            self._emit_status(state, state.status)  # type: ignore[attr-defined]

    # --- goals ---
    def get_goal(self, tid: str) -> dict[str, Any]:
        state = self._get(tid)  # type: ignore[attr-defined]
        if state is None:
            raise KeyError(tid)
        g = getattr(state, "goal", None)
        return {"goal": g.as_dict() if g else None}

    def set_goal(
        self,
        tid: str,
        *,
        description: str,
        acceptance: str = "",
        max_rounds: int = goals.DEFAULT_MAX_ROUNDS,
    ) -> dict[str, Any]:
        state = self._get(tid)  # type: ignore[attr-defined]
        if state is None:
            raise KeyError(tid)
        goal = goals.create_goal(description, acceptance=acceptance, max_rounds=max_rounds)
        with state.lock:
            state.goal = goal
        self._persist_threads()  # type: ignore[attr-defined]
        self._push(state, "goal", goal.as_dict())  # type: ignore[attr-defined]
        return {"goal": goal.as_dict()}

    def goal_action(self, tid: str, action: str, **fields: Any) -> dict[str, Any]:
        state = self._get(tid)  # type: ignore[attr-defined]
        if state is None:
            raise KeyError(tid)
        action = (action or "").strip().lower()
        payload: dict[str, Any] | None
        with state.lock:
            goal = getattr(state, "goal", None)
            if action == "clear":
                state.goal = None
                payload = None
            elif goal is None:
                raise ValueError("当前会话没有目标")
            elif action == "pause":
                goals.pause_goal(goal)
                payload = goal.as_dict()
            elif action == "resume":
                goals.resume_goal(goal)
                payload = goal.as_dict()
            elif action == "edit":
                goals.edit_goal(
                    goal,
                    description=fields.get("description"),
                    acceptance=fields.get("acceptance"),
                    max_rounds=fields.get("max_rounds"),
                )
                payload = goal.as_dict()
            else:
                raise ValueError("action 必须是 pause / resume / edit / clear")
        # 切勿在 state.lock 内调用 _push（其内部也会加同一把锁）
        self._persist_threads()  # type: ignore[attr-defined]
        self._push(state, "goal", payload)  # type: ignore[attr-defined]
        return {"goal": payload}

    def maybe_handle_goal_slash(self, tid: str, text: str) -> dict[str, Any] | None:
        parsed = goals.parse_goal_slash(text)
        if parsed is None:
            return None
        action, rest = parsed
        if action == "start":
            # 支持：/goal 描述 || 验收 || 轮次
            parts = [p.strip() for p in rest.split("||")]
            description = parts[0] if parts else ""
            acceptance = parts[1] if len(parts) > 1 else ""
            max_rounds = goals.DEFAULT_MAX_ROUNDS
            if len(parts) > 2:
                max_rounds = goals.clamp_max_rounds(parts[2])
            if not description:
                raise ValueError("用法：/goal <目标描述> 或 /goal pause|resume|edit|clear")
            result = self.set_goal(
                tid, description=description, acceptance=acceptance, max_rounds=max_rounds
            )
            # 立即启动第一轮
            prompt = goals.next_prompt(goals.GoalState.from_dict(result["goal"]))  # type: ignore[arg-type]
            self.post_message(tid, prompt)  # type: ignore[attr-defined]
            return result
        if action == "edit" and rest:
            return self.goal_action(tid, "edit", description=rest)
        return self.goal_action(tid, action)

    def _advance_goal_after_ask(self, state: "ThreadState", *, result_text: str, failed: bool) -> None:
        goal = getattr(state, "goal", None)
        if goal is None or goal.status not in {goals.STATUS_RUNNING, goals.STATUS_PAUSED}:
            return
        if goal.status == goals.STATUS_PAUSED:
            return
        goals.advance_after_round(goal, result_text=result_text, failed=failed)
        self._persist_threads()  # type: ignore[attr-defined]
        self._push(state, "goal", goal.as_dict())  # type: ignore[attr-defined]
        if goals.should_continue(goal):
            prompt = goals.next_prompt(goal)
            # 异步推进下一轮，避免在 _run_ask finally 里重入过深
            tid = state.id

            def _next():
                time.sleep(0.2)
                try:
                    self.post_message(tid, prompt)  # type: ignore[attr-defined]
                except Exception:
                    pass

            threading.Thread(target=_next, daemon=True, name=f"goal-next-{tid}").start()

    # --- browser ---
    def get_browser_settings(self) -> dict[str, Any]:
        data = self.browser_policy.settings.as_dict()
        data["launch_hint"] = browser.launch_hint(data.get("cdp_endpoint"))
        if data.get("attached") and self._browser_cdp is not None:
            probe = self._browser_cdp.list_tabs()
            data["probe"] = probe
        else:
            data["probe"] = {"ok": False, "tabs": [], "hint": data["launch_hint"]}
        return data

    def update_browser_settings(self, data: dict[str, Any]) -> dict[str, Any]:
        fields = {}
        for key in ("allow_domains", "block_domains", "cdp_endpoint", "attached"):
            if key in data:
                fields[key] = data[key]
        self.browser_policy.update(**fields)
        if "cdp_endpoint" in fields or fields.get("attached"):
            if self.browser_policy.settings.attached:
                self._browser_cdp = browser.CdpSession(self.browser_policy.settings.cdp_endpoint)
            else:
                self._browser_cdp = None
        return self.get_browser_settings()

    def browser_probe(self) -> dict[str, Any]:
        ep = self.browser_policy.settings.cdp_endpoint
        result = browser.probe_cdp(ep)
        if result.get("ok"):
            self.browser_policy.update(attached=True)
            self._browser_cdp = browser.CdpSession(ep)
        return result

    def browser_disconnect(self) -> dict[str, Any]:
        self.browser_policy.update(attached=False)
        self._browser_cdp = None
        return {"ok": True, "attached": False}

    def browser_check_url(self, url: str, *, for_preview: bool = True) -> dict[str, Any]:
        return self.browser_policy.check_url(url, for_preview=for_preview)

    def browser_fetch(self, url: str) -> dict[str, Any]:
        check = self.browser_policy.check_url(url, for_preview=False)
        if not check.get("allowed") and not check.get("needs_approval"):
            return {"ok": False, "error": check.get("reason")}
        return browser.fetch_url_text(url)

    # --- voice ---
    def get_voice_settings(self) -> dict[str, Any]:
        return self.voice_store.settings.public_dict()

    def update_voice_settings(self, data: dict[str, Any]) -> dict[str, Any]:
        return self.voice_store.update(data, previous_key=self.voice_store.settings.api_key)

    def transcribe_audio(self, *, audio_b64: str, filename: str = "audio.webm") -> dict[str, Any]:
        raw = base64.b64decode(audio_b64)
        settings = self.voice_store.settings
        if settings.backend == "browser":
            return {
                "ok": False,
                "error": "当前配置为浏览器原生语音识别，请在客户端本地完成转写",
                "browser_fallback": True,
            }
        base, key, model = voice.resolve_credentials(
            settings,
            provider_base_url=str(self.settings.base_url),  # type: ignore[attr-defined]
            provider_api_key=str(self.settings.api_key),  # type: ignore[attr-defined]
        )
        if not base or not key:
            return {
                "ok": False,
                "error": "未配置转写接口或 API Key，请到「设置 > 语音」配置",
                "browser_fallback": bool(settings.browser_fallback),
            }
        return voice.transcribe_openai_compatible(
            raw, filename=filename, base_url=base, api_key=key, model=model
        )

    # --- auto review prefs ---
    def set_auto_review_rules(self, rules: str) -> dict[str, Any]:
        self.auto_review_rules = str(rules or "")
        # 触发 ui prefs 持久化（由 hub._persist_ui_prefs 合并字段）
        self._persist_ui_prefs()  # type: ignore[attr-defined]
        return {"auto_review_rules": self.auto_review_rules}

    def prepare_agent_phase2b(self, state: "ThreadState") -> None:
        agent = state.agent
        if agent is None:
            return
        agent.ctx.browser_policy = self.browser_policy
        agent.ctx.browser_cdp = self._browser_cdp
        # 注册浏览器工具（幂等）
        names = set(agent.registry.names())
        if "browser_open" not in names:
            browser_tools.register(agent.registry)
        # 目标状态同步到 summary 即可；计划模式等已由 2A 处理

    def _confirm_with_auto_review(self, state: "ThreadState", reason: str) -> bool:
        """「帮我批准」：先独立审查，approve 放行；block/异常 fail-closed 走人审。"""
        if getattr(self, "approval_mode", "ask") != "approve_for_me":
            return self._confirm_human(state, reason)  # type: ignore[attr-defined]

        user_instruction = self._latest_user_text(state)
        action_name, action_detail = _split_action_reason(reason)
        decision = self._run_auto_review(
            user_instruction=user_instruction,
            action_name=action_name,
            action_detail=action_detail or reason,
        )
        if decision.approved:
            self._push(  # type: ignore[attr-defined]
                state,
                "auto_review",
                {
                    "decision": "approve",
                    "risk": decision.risk,
                    "reason": decision.reason,
                    "message": auto_review.audit_message(decision),
                },
            )
            return True

        # fail-closed：弹出常规审批，理由前缀标注自动审查拦截
        blocked_reason = auto_review.audit_message(decision) + "\n" + reason
        return self._confirm_human(state, blocked_reason)  # type: ignore[attr-defined]

    def _latest_user_text(self, state: "ThreadState") -> str:
        with state.lock:
            events = list(state.events)
        for ev in reversed(events):
            if ev.kind == "user":
                return str((ev.payload or {}).get("text") or "")
        return ""

    def _run_auto_review(
        self,
        *,
        user_instruction: str,
        action_name: str,
        action_detail: str,
    ) -> ReviewDecision:
        if getattr(self, "mock", False):
            # mock 环境：默认 block（fail-closed），测试可注入
            injector = getattr(self, "_mock_auto_review", None)
            if callable(injector):
                return injector(
                    user_instruction=user_instruction,
                    action_name=action_name,
                    action_detail=action_detail,
                )
            return ReviewDecision(
                decision="block",
                risk="medium",
                reason="mock 环境未注入审查结果，已拦截",
                source="error",
            )

        settings = self.settings  # type: ignore[attr-defined]
        if not settings.has_api_key:
            return ReviewDecision(
                decision="block",
                risk="high",
                reason="未配置 API Key，无法自动审查，已拦截并交你确认",
                source="error",
            )

        client = OpenAICompatClient(settings)

        def _chat(messages, tools=None, on_text=None, on_status=None):
            return client.chat(messages, tools=tools, on_text=on_text, on_status=on_status)

        try:
            return auto_review.review_action(
                llm_chat=_chat,
                user_instruction=user_instruction,
                action_name=action_name,
                action_detail=action_detail,
                review_rules=self.auto_review_rules,
                timeout_sec=float(self.auto_review_timeout or auto_review.DEFAULT_TIMEOUT_SEC),
            )
        except LLMError as exc:
            return ReviewDecision(
                decision="block",
                risk="high",
                reason=f"自动审查调用失败：{redact_text(str(exc))[:160]}",
                source="error",
            )


def _split_action_reason(reason: str) -> tuple[str, str]:
    text = (reason or "").strip()
    if "：" in text:
        name, _, detail = text.partition("：")
        return name.strip() or "action", detail.strip() or text
    if ":" in text:
        name, _, detail = text.partition(":")
        return name.strip() or "action", detail.strip() or text
    return "action", text
