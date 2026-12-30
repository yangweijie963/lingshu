"""流式 Markdown 死循环、状态 SSE 控制态必达、审批 Windows 路径反斜杠。"""

from __future__ import annotations

import json
import queue
import subprocess
import tempfile
from pathlib import Path
from shutil import which

import pytest

from lingshu.config import Settings
from lingshu.hub import LingshuHub, ThreadStatusSubscriber, _STATUS_CONTROL_VALUES
from lingshu.pairing import PairingStore

ROOT = Path(__file__).resolve().parents[1]
APP_JS = ROOT / "src" / "lingshu" / "desktop_ui" / "app.js"


def _node_bin() -> str | None:
    for cand in ("node", "nodejs"):
        if which(cand):
            return cand
    return None


def _render_markdown_snippet() -> str:
    js = APP_JS.read_text(encoding="utf-8")
    start = js.index("function escapeHtml")
    end = js.index("function payloadText")
    return js[start:end]


def test_render_markdown_streaming_heading_prefix_does_not_hang() -> None:
    """回归：流式 `### `（标题空格已到、emoji 未到）不得死循环。"""
    node = _node_bin()
    if node is None:
        pytest.skip("需要 node")

    snippet = _render_markdown_snippet()
    harness = f"""
{snippet}
function mustFinish(label, input) {{
  const started = Date.now();
  const html = renderMarkdown(input);
  const ms = Date.now() - started;
  if (ms > 500) throw new Error(label + " took too long: " + ms + "ms");
  return html;
}}
const samples = [];
samples.push(mustFinish("hashes-only", "###"));
samples.push(mustFinish("hashes-space", "### "));
samples.push(mustFinish("hashes-tab", "###\\t"));
samples.push(mustFinish("prefix-then-emoji", "情况如下：\\n\\n### "));
samples.push(mustFinish("complete-emoji", "### 📁 工作目录结构"));
samples.push(mustFinish("flood-then-complete", "a".repeat(200) + "\\n### 📁 工作目录结构\\n- item"));
console.log(JSON.stringify({{
  samples,
  hasFolder: samples[4].includes("📁") || samples[4].includes("工作目录"),
  hasH3: samples[4].includes('md-h3'),
  incompleteIsParagraph: samples[1].includes("md-p") && samples[1].includes("###"),
}}));
"""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "md_stream_hang.js"
        path.write_text(harness, encoding="utf-8")
        completed = subprocess.run(
            [node, str(path)],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
        )
    assert completed.returncode == 0, completed.stderr
    data = json.loads(completed.stdout)
    assert data["incompleteIsParagraph"] is True
    assert data["hasH3"] is True
    assert data["hasFolder"] is True


def test_app_js_has_busy_watchdog_and_event_isolation() -> None:
    js = APP_JS.read_text(encoding="utf-8")
    assert "function ensureBusyWatchdog" in js
    assert "function syncThreadFromServer" in js
    assert "isStreamingHeadingPrefix" in js
    assert "handleEvent failed" in js
    assert "syncThreadFromServer handleEvent failed" in js
    assert "busyWatchTimer" in js
    assert "after=${state.lastEventId}" in js or "after=${" in js


def test_hub_high_frequency_deltas_preserve_assistant_and_done(tmp_path: Path) -> None:
    """高频逐字 delta（含 emoji 标题）后 assistant+done 必可达，after_id 可补拉。"""
    settings = Settings(workdir=tmp_path / "work", model="m", api_key="k")
    settings.workdir.mkdir(parents=True, exist_ok=True)
    hub = LingshuHub(
        settings,
        mock=True,
        pairing=PairingStore(path=tmp_path / "companion.json"),
        threads_path=tmp_path / "threads.json",
    )
    summary = hub.create_thread(title="stream-flood")
    tid = summary["id"]
    state = hub._get(tid)
    assert state is not None

    pieces = ["情况如下：", "\n\n", "###", " ", "📁", " 工作目录结构", "\n", "- a\n", "- b\n"]
    # 模拟 500+ 高频 delta
    flood = []
    for _ in range(60):
        flood.extend(pieces)
    assert len(flood) >= 500

    for piece in flood:
        hub._push(state, "delta", {"text": piece})
    final = "".join(flood) + "\n完整结尾。"
    hub._push(state, "assistant", {"text": final, "steps": 1})
    with state.lock:
        state.status = "idle"
    hub._push(state, "done", {"ok": True})

    # 全量 after=0
    payload = hub.events_after(tid, 0)
    assert payload is not None
    kinds = [e["kind"] for e in payload["events"]]
    assert "assistant" in kinds
    assert "done" in kinds
    assistant = next(e for e in payload["events"] if e["kind"] == "assistant")
    assert "📁" in assistant["payload"]["text"]
    assert "工作目录结构" in assistant["payload"]["text"]
    done = next(e for e in payload["events"] if e["kind"] == "done")
    assert done["payload"].get("ok") is True

    # after_id 补拉：只取最后两条控制事件
    last_delta_id = max(e["id"] for e in payload["events"] if e["kind"] == "delta")
    caught = hub.events_after(tid, last_delta_id)
    assert caught is not None
    caught_kinds = [e["kind"] for e in caught["events"]]
    assert caught_kinds == ["assistant", "done"]


def test_status_queue_control_events_not_dropped_when_full(tmp_path: Path) -> None:
    settings = Settings(workdir=tmp_path / "work", model="m", api_key="k")
    settings.workdir.mkdir(parents=True, exist_ok=True)
    hub = LingshuHub(
        settings,
        mock=True,
        pairing=PairingStore(path=tmp_path / "companion.json"),
        threads_path=tmp_path / "threads.json",
    )
    sub = ThreadStatusSubscriber(queue=queue.Queue(maxsize=2))
    # 填满
    sub.queue.put_nowait({"status": "running", "thread_id": "t1"})
    sub.queue.put_nowait({"status": "running", "thread_id": "t1"})
    # 控制态必须入队成功
    hub._enqueue_status_payload(
        sub, {"status": "idle", "thread_id": "t1", "title": "x", "prev_status": "running"}
    )
    items = []
    while True:
        try:
            items.append(sub.queue.get_nowait())
        except queue.Empty:
            break
    assert any(i.get("status") == "idle" for i in items)
    assert "idle" in _STATUS_CONTROL_VALUES


def test_shell_confirm_display_preserves_windows_backslashes(tmp_path: Path) -> None:
    """审批展示走 shell 工具层原文，不依赖 safety.normalize 的展示串。"""
    from lingshu.tools.base import ToolContext
    from lingshu.tools.shell import _run_shell

    cmd = r"cd C:\Users\72221544\AppData\Local\Programs\Lingshu && pip install pyinstxtractor"
    seen: list[str] = []

    def confirm(reason: str) -> bool:
        seen.append(reason)
        return False

    ctx = ToolContext(
        workdir=tmp_path,
        confirm_shell=True,
        confirm=confirm,
        auto_approve=False,
    )
    out = _run_shell(ctx, {"command": cmd})
    assert seen, "应弹出审批"
    assert r"C:\Users\72221544\AppData\Local\Programs\Lingshu" in seen[0]
    assert "C:Users72221544" not in seen[0]
    assert "用户拒绝" in out or "拒绝" in out
