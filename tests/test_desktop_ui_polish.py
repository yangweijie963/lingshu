"""桌面 UI：OpenRouter 免费模型预设、Markdown 标题/表格、反斜杠与会话标题。"""

from __future__ import annotations

import re
import threading
from pathlib import Path

import httpx
import pytest

from lingshu.config import Settings
from lingshu.hub import LingshuHub
from lingshu.pairing import PairingStore
from lingshu.serve import create_server

ROOT = Path(__file__).resolve().parents[1]
APP_JS = ROOT / "src" / "lingshu" / "desktop_ui" / "app.js"
APP_CSS = ROOT / "src" / "lingshu" / "desktop_ui" / "app.css"

OPENROUTER_FREE_MODELS = [
    "openrouter/free",
    "scaledown/toolcall:free",
    "scaledown/toolcall-fast:free",
    "z-ai/glm-5.3:free",
    "nvidia/nemotron-3-ultra-550b-a55b:free",
    "nvidia/nemotron-3.5-super-vl:free",
    "nvidia/nemotron-3.5-lightning:free",
    "google/gemma-4-31b-it:free",
    "google/gemma-4-26b-a4b-it:free",
    "recursive/flint-v1.1:free",
]


@pytest.fixture()
def hub_server(tmp_path: Path):
    settings = Settings(workdir=tmp_path, model="deepseek-chat", api_key="")
    pairing = PairingStore(path=tmp_path / "companion.json")
    hub = LingshuHub(settings, mock=True, pairing=pairing)
    httpd = create_server(hub, host="127.0.0.1", port=0)
    port = httpd.server_address[1]
    httpd.listen_port = port
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    try:
        yield hub, base, port
    finally:
        httpd.shutdown()
        httpd.server_close()


def _model_presets_block(js: str) -> str:
    m = re.search(r"const MODEL_PRESETS\s*=\s*\[(.*?)\];", js, re.S)
    assert m, "MODEL_PRESETS 未找到"
    return m.group(1)


def test_model_presets_are_openrouter_free_models() -> None:
    js = APP_JS.read_text(encoding="utf-8")
    block = _model_presets_block(js)
    for model in OPENROUTER_FREE_MODELS:
        assert f'"{model}"' in block
    # 旧硬编码预设不应再出现在 MODEL_PRESETS 中
    for legacy in ("deepseek-chat", "deepseek-reasoner", "gpt-4o", "gpt-4.1"):
        assert f'"{legacy}"' not in block
    assert "fillModelSelect" in js
    assert "__custom__" in js
    assert "promptCustomModel" in js
    assert "window.prompt" not in js
    # 当前配置模型（即便不在预设里）仍会被放到列表顶部
    assert "if (cur) options.push(cur)" in js


def test_markdown_headings_and_tables_in_js_and_css() -> None:
    js = APP_JS.read_text(encoding="utf-8")
    css = APP_CSS.read_text(encoding="utf-8")
    assert "function renderMarkdown" in js
    assert 'class="md-h' in js
    assert "md-table-wrap" in js
    assert 'class="md-table"' in js
    assert "isTableSeparatorRow" in js
    assert "splitTableRow" in js
    for level in range(1, 7):
        assert f".md-h{level}" in css
    assert ".md-table-wrap" in css
    assert "overflow-x: auto" in css
    assert ".md-table" in css


def test_render_markdown_logic_via_node_subprocess() -> None:
    """用 Node 抽出并执行 renderMarkdown 相关纯函数，验证标题/表格/反斜杠。"""
    js = APP_JS.read_text(encoding="utf-8")
    # 截取从 escapeHtml 到 renderMarkdown 结束（含表格辅助函数）
    start = js.index("function escapeHtml")
    end = js.index("function payloadText")
    snippet = js[start:end]
    harness = f"""
{snippet}
const samples = [];
samples.push(renderMarkdown("# 标题一\\n## 标题二"));
samples.push(renderMarkdown("| A | B |\\n| --- | ---: |\\n| 1 | 2 |"));
samples.push(renderMarkdown("`src\\\\lingshu\\\\*.py`"));
samples.push(renderMarkdown("普通路径 src\\\\lingshu\\\\app.js"));
samples.push(renderMarkdown("### "));
samples.push(renderMarkdown("### 📁 工作目录结构"));
console.log(JSON.stringify(samples));
"""
    import json
    import subprocess
    import tempfile

    node = None
    for cand in ("node", "nodejs"):
        from shutil import which

        if which(cand):
            node = cand
            break
    if node is None:
        pytest.skip("需要 node 以运行 Markdown 渲染断言")

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "md_harness.js"
        path.write_text(harness, encoding="utf-8")
        # 显式 UTF-8：Windows GBK 代码页下 text=True 会把中文输出解错/抛错
        completed = subprocess.run(
            [node, str(path)],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            check=True,
        )
        out = completed.stdout or ""
    rendered = json.loads(out)
    assert '<h1 class="md-h1">' in rendered[0]
    assert "标题一" in rendered[0]
    assert '<h2 class="md-h2">' in rendered[0]
    assert '<div class="md-table-wrap">' in rendered[1]
    assert '<table class="md-table">' in rendered[1]
    assert "<th" in rendered[1] and "<td" in rendered[1]
    assert "text-align:right" in rendered[1]
    # 反斜杠在 HTML 文本中原样保留（经 escapeHtml，不剥离）
    assert "src\\lingshu\\*.py" in rendered[2]
    assert "src\\lingshu\\app.js" in rendered[3]
    # 流式半截标题不得挂死；完整 emoji 标题正常
    assert "md-p" in rendered[4] and "###" in rendered[4]
    assert "md-h3" in rendered[5]
    assert "📁" in rendered[5] or "工作目录" in rendered[5]


def test_approval_order_finalizes_stream_before_system() -> None:
    js = APP_JS.read_text(encoding="utf-8")
    assert "function finalizeStreamNode" in js
    # 工具步骤与系统/审批消息都会先收束流式气泡
    assert "finalizeStreamNode();" in js
    proc = js.index("function appendProcessStep")
    sys_msg = js.index("function appendSystemMessage")
    assert "finalizeStreamNode()" in js[proc : proc + 400]
    assert "finalizeStreamNode()" in js[sys_msg : sys_msg + 400]
    # 审批仍走 appendSystemMessage（按事件顺序），而非事后追加到助手气泡后
    assert 'kindName === "approval" || kindName === "approval_resolved"' in js


def test_backslash_preservation_uses_text_content() -> None:
    js = APP_JS.read_text(encoding="utf-8")
    # 内联审批卡片与系统气泡使用 textContent，避免反斜杠被 HTML 吃掉
    assert "body.textContent = state.pendingApprovalReason" in js or "textContent = state.pendingApprovalReason" in js
    assert "bubble.textContent = text == null ? \"\" : String(text)" in js
    # 不应存在对审批 reason 的反斜杠剥离
    assert re.search(r"pendingApprovalReason.*replace\(/\\+/", js) is None


def test_thread_header_title_syncs_with_active_thread(hub_server) -> None:
    js = APP_JS.read_text(encoding="utf-8")
    assert "function syncActiveThreadHeaderTitle" in js
    assert "el.threadTitle.textContent = cur.title" in js
    assert "el.threadTitle.textContent = summary.title" in js

    hub, base, _port = hub_server
    token = hub.pairing.ensure_desktop_token()
    with httpx.Client(timeout=5.0) as client:
        created = client.post(
            f"{base}/v1/threads",
            headers={"X-Lingshu-Token": token},
            json={"title": "新会话"},
        )
        assert created.status_code == 201
        tid = created.json()["id"]
        # 首条消息会把标题改成用户内容前缀
        posted = client.post(
            f"{base}/v1/threads/{tid}/messages",
            headers={"X-Lingshu-Token": token},
            json={"text": "你是谁"},
        )
        assert posted.status_code in {200, 202}
        assert posted.json()["title"] == "你是谁"
        detail = client.get(
            f"{base}/v1/threads/{tid}",
            headers={"X-Lingshu-Token": token},
        )
        assert detail.status_code == 200
        assert detail.json()["title"] == "你是谁"

        # 静态资源含同步逻辑
        app = client.get(f"{base}/app/app.js")
        assert app.status_code == 200
        assert "syncActiveThreadHeaderTitle" in app.text
        assert "openrouter/free" in app.text
