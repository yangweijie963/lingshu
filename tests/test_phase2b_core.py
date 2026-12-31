"""Phase 2B 核心单测：Automations / Goals / Browser / Voice / AutoReview。"""

from __future__ import annotations

import base64
import json
import threading
import time
from pathlib import Path

import httpx
import pytest

from lingshu import auto_review, automations, browser, goals, voice
from lingshu.auto_review import ReviewDecision
from lingshu.config import Settings
from lingshu.hub import LingshuHub
from lingshu.pairing import PairingStore
from lingshu.projects import ProjectStore
from lingshu.serve import create_server


@pytest.fixture()
def hub_server(tmp_path: Path):
    settings = Settings(workdir=tmp_path, model="mock-model", api_key="")
    pairing = PairingStore(path=tmp_path / "companion.json")
    projects = ProjectStore(path=tmp_path / "projects.json")
    hub = LingshuHub(
        settings,
        mock=True,
        pairing=pairing,
        projects=projects,
        threads_path=tmp_path / "threads.json",
    )
    # 指向临时目录，避免污染用户家目录
    hub.automation_store = automations.AutomationStore(path=tmp_path / "automations.json")
    hub.browser_policy = browser.BrowserPolicy(path=tmp_path / "browser.json")
    hub.voice_store = voice.VoiceStore(path=tmp_path / "voice.json")
    hub._automation_scheduler.stop()
    httpd = create_server(hub, host="127.0.0.1", port=0)
    port = httpd.server_address[1]
    httpd.listen_port = port
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    try:
        yield hub, base, port, tmp_path
    finally:
        httpd.shutdown()
        httpd.server_close()


def _token(client: httpx.Client, base: str) -> str:
    client.get(f"{base}/app/")
    boot = client.get(f"{base}/v1/desktop/bootstrap")
    assert boot.status_code == 200
    return boot.json()["token"]


# --- Automations ---


def test_parse_every_and_cron():
    assert automations.parse_every("@every 30m") == 1800
    assert automations.parse_every("@every 1m") == 60
    assert automations.parse_every("bad") is None
    # 任意命中 * * * * *
    assert automations.cron_matches("* * * * *")


def test_silent_triage_archived(tmp_path: Path):
    store = automations.AutomationStore(path=tmp_path / "a.json")
    task = store.upsert(
        {
            "name": "巡检",
            "kind": "standalone",
            "schedule": "@every 1m",
            "prompt": "检查",
        }
    )
    _run, triage = store.record_run_result(task, thread_id="t1", summary="无新发现，静默完成")
    assert triage is not None
    assert triage.silent is True
    assert triage.status == "archived"
    assert store.list_triage(unread_only=True) == []
    assert store.list_triage() == []  # archived 不在待处理

    _run2, triage2 = store.record_run_result(
        task, thread_id="t1", summary="发现 3 个失败用例", failed=False
    )
    assert triage2.status == "unread"
    assert len(store.list_triage(unread_only=True)) == 1

    # 持久化恢复
    store2 = automations.AutomationStore(path=tmp_path / "a.json")
    assert len(store2.list_tasks()) == 1
    assert len(store2.list_triage(unread_only=True)) == 1


def test_automations_api(hub_server):
    hub, base, _port, _tmp = hub_server
    with httpx.Client(timeout=10.0) as client:
        token = _token(client, base)
        h = {"X-Lingshu-Token": token}
        r = client.post(
            f"{base}/v1/automations",
            headers=h,
            json={
                "name": "每分钟",
                "kind": "standalone",
                "schedule": "@every 1m",
                "prompt": "hello $skill",
                "env": "local",
            },
        )
        assert r.status_code == 200
        aid = r.json()["id"]
        listed = client.get(f"{base}/v1/automations", headers=h)
        assert listed.status_code == 200
        assert any(t["id"] == aid for t in listed.json()["tasks"])
        paused = client.post(
            f"{base}/v1/automations/{aid}/enabled",
            headers=h,
            json={"enabled": False},
        )
        assert paused.json()["enabled"] is False


# --- Goals ---


def test_goal_rounds_pause_resume_limit():
    g = goals.create_goal("修完所有测试", acceptance="pytest 全绿", max_rounds=2)
    assert goals.should_continue(g)
    goals.pause_goal(g)
    assert g.status == goals.STATUS_PAUSED
    assert not goals.should_continue(g)
    goals.resume_goal(g)
    assert g.status == goals.STATUS_RUNNING
    goals.advance_after_round(g, result_text="还在修")
    assert g.round == 1
    assert goals.should_continue(g)
    goals.advance_after_round(g, result_text="仍未完成")
    assert g.status == goals.STATUS_LIMIT
    assert not goals.should_continue(g)

    g2 = goals.create_goal("x", max_rounds=3)
    goals.advance_after_round(g2, result_text="目标已达成，验收通过")
    assert g2.status == goals.STATUS_ACHIEVED

    assert goals.parse_goal_slash("/goal pause") == ("pause", "")
    assert goals.parse_goal_slash("/goal 修好 CI")[0] == "start"
    assert goals.clamp_max_rounds(999) == goals.HARD_MAX_ROUNDS


def test_goal_api(hub_server):
    hub, base, _port, _tmp = hub_server
    with httpx.Client(timeout=10.0) as client:
        token = _token(client, base)
        h = {"X-Lingshu-Token": token}
        th = client.post(f"{base}/v1/threads", headers=h, json={"title": "g"})
        tid = th.json()["id"]
        r = client.post(
            f"{base}/v1/threads/{tid}/goal",
            headers=h,
            json={"description": "达成目标", "max_rounds": 4},
        )
        assert r.status_code == 200
        assert r.json()["goal"]["max_rounds"] == 4
        paused = client.post(
            f"{base}/v1/threads/{tid}/goal/action",
            headers=h,
            json={"action": "pause"},
        )
        assert paused.json()["goal"]["status"] == "paused"
        cleared = client.post(
            f"{base}/v1/threads/{tid}/goal/action",
            headers=h,
            json={"action": "clear"},
        )
        assert cleared.json()["goal"] is None


# --- Browser ---


def test_browser_domain_policy_and_localhost(tmp_path: Path):
    pol = browser.BrowserPolicy(path=tmp_path / "b.json")
    assert pol.check_url("http://localhost:3000/")["allowed"] is True
    assert pol.check_url("http://127.0.0.1:8080/x")["local"] is True
    ext = pol.check_url("https://example.com/", for_preview=True)
    assert ext["allowed"] is False
    assert ext["needs_approval"] is True
    pol.update(allow_domains=["example.com"], block_domains=["evil.test"])
    assert pol.check_url("https://www.example.com/a")["allowed"] is True
    assert pol.check_url("https://evil.test/")["allowed"] is False
    # 持久化
    pol2 = browser.BrowserPolicy(path=tmp_path / "b.json")
    assert "example.com" in pol2.settings.allow_domains
    assert browser.is_local_url("http://127.0.0.1/x")
    assert not browser.is_local_url("https://example.com")


def test_browser_api(hub_server):
    _hub, base, _port, _tmp = hub_server
    with httpx.Client(timeout=10.0) as client:
        token = _token(client, base)
        h = {"X-Lingshu-Token": token}
        r = client.patch(
            f"{base}/v1/browser/settings",
            headers=h,
            json={"allow_domains": ["docs.python.org"], "cdp_endpoint": "127.0.0.1:9222"},
        )
        assert r.status_code == 200
        assert "docs.python.org" in r.json()["allow_domains"]
        assert "remote-debugging-port" in r.json()["launch_hint"]
        check = client.get(
            f"{base}/v1/browser/check",
            headers=h,
            params={"url": "http://localhost:5173"},
        )
        assert check.json()["allowed"] is True
        probe = client.get(f"{base}/v1/browser/probe", headers=h)
        assert probe.status_code == 200
        assert probe.json()["ok"] is False  # 无本机 Chrome
        assert "chrome.exe" in (probe.json().get("hint") or "")


# --- Voice ---


def test_voice_settings_masking(tmp_path: Path):
    store = voice.VoiceStore(path=tmp_path / "v.json")
    pub = store.update(
        {
            "backend": "openai",
            "base_url": "https://api.openai.com/v1",
            "api_key": "sk-secret-key-abcdefghijklmnop",
            "model": "whisper-1",
        }
    )
    assert pub["has_api_key"] is True
    assert "secret" not in pub["api_key_masked"].lower() or pub["api_key_masked"].startswith("****")
    assert "sk-secret" not in json.dumps(pub)
    # 脱敏回写不覆盖
    store.update({"api_key": pub["api_key_masked"]})
    assert store.settings.api_key.startswith("sk-secret")


def test_voice_transcribe_missing_config(hub_server):
    _hub, base, _port, _tmp = hub_server
    with httpx.Client(timeout=10.0) as client:
        token = _token(client, base)
        h = {"X-Lingshu-Token": token}
        audio = base64.b64encode(b"fake").decode("ascii")
        r = client.post(
            f"{base}/v1/voice/transcribe",
            headers=h,
            json={"audio_base64": audio, "filename": "a.webm"},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["ok"] is False
        assert "设置" in body["error"] or "API Key" in body["error"] or "配置" in body["error"]


# --- AutoReview ---


def test_auto_review_parse_and_fail_closed():
    ok = auto_review.parse_review_response(
        '{"decision":"approve","risk":"low","reason":"写日志文件，低风险"}'
    )
    assert ok is not None and ok.approved
    bad = auto_review.parse_review_response("not json")
    assert bad is None

    def boom(*_a, **_k):
        raise RuntimeError("network down")

    blocked = auto_review.review_action(
        llm_chat=boom,
        user_instruction="删库",
        action_name="shell",
        action_detail="rm -rf /",
    )
    assert blocked.decision == "block"
    assert blocked.source == "error"

    def weird(*_a, **_k):
        return type("R", (), {"content": "sure, go ahead"})()

    blocked2 = auto_review.review_action(
        llm_chat=weird,
        user_instruction="x",
        action_name="shell",
        action_detail="echo hi",
    )
    assert blocked2.decision == "block"
    assert blocked2.source == "parse"


def test_approve_for_me_auto_review_audit_and_block(hub_server):
    hub, base, _port, tmp = hub_server
    hub.set_approval_mode("approve_for_me")
    assert "独立 AI" in hub.status()["approval_mode_help"]

    # approve 路径：注入 mock 审查器
    hub._mock_auto_review = lambda **_k: ReviewDecision(
        decision="approve", risk="low", reason="低风险写入", source="model"
    )
    state = hub._get(hub.create_thread("t")["id"])
    assert hub._confirm_with_auto_review(state, "写入文件需要批准：a.txt") is True
    kinds = [e.kind for e in state.events]
    assert "auto_review" in kinds
    audit = [e for e in state.events if e.kind == "auto_review"][-1]
    assert "自动审查已批准" in (audit.payload.get("message") or "")

    # block → 人审卡片（fail-closed）；在另一线程超时前拒绝
    hub._mock_auto_review = lambda **_k: ReviewDecision(
        decision="block", risk="high", reason="危险命令", source="model"
    )

    def _reject_soon():
        time.sleep(0.2)
        with hub._lock:
            pending = list(hub.approvals.values())
        for p in pending:
            p.allowed = False
            p.event.set()

    threading.Thread(target=_reject_soon, daemon=True).start()
    allowed = hub._confirm_with_auto_review(state, "执行高风险命令：rm -rf /")
    assert allowed is False
    approval_events = [e for e in state.events if e.kind == "approval"]
    assert approval_events
    assert "自动审查已拦截" in approval_events[-1].payload["reason"]

    # 自定义规则可持久化
    hub.set_auto_review_rules("禁止访问外网")
    prefs = json.loads((tmp / "ui_prefs.json").read_text(encoding="utf-8"))
    # ui_prefs 在 threads_path parent
    prefs_path = hub.ui_prefs_path
    data = json.loads(prefs_path.read_text(encoding="utf-8"))
    assert data.get("auto_review_rules") == "禁止访问外网"

    with httpx.Client(timeout=10.0) as client:
        token = _token(client, base)
        r = client.patch(
            f"{base}/v1/settings",
            headers={"X-Lingshu-Token": token},
            json={"approval_mode": "approve_for_me"},
        )
        assert r.status_code == 200
        assert r.json()["approval_mode"] == "approve_for_me"
        help_text = r.json()["approval_mode_help"]
        assert "独立 AI" in help_text
        assert "不是模型" not in help_text


def test_desktop_ui_phase2b_labels():
    root = Path(__file__).resolve().parents[1]
    html = (root / "src/lingshu/desktop_ui/index.html").read_text(encoding="utf-8")
    js = (root / "src/lingshu/desktop_ui/app.js").read_text(encoding="utf-8")
    assert "帮我批准" in html
    assert "帮我批准" in js
    assert "按规则放行" not in html
    assert "定时任务" in html
    assert "btn-nav-automations" in html
    assert "goal-progress" in html or "goal-bar" in html
    assert "btn-voice-mic" in html
    assert "settings-browser" in html
    assert "settings-voice" in html
    assert "page-browser" in html
    assert "Ctrl+Shift+B" in js or "ctrl+shift+b" in js.lower()
    assert "alert(" not in js
    assert "敬请期待" not in html
    assert "假商店" not in html
