"""Regression tests for Windows打回项：块级 git、流式 LLM 错误体、设置弹窗裁切。"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from unittest.mock import MagicMock

import httpx
import pytest

from lingshu.config import Settings
from lingshu.llm import LLMError, OpenAICompatClient
from lingshu.workspace_git import _normalize_patch_text, _write_patch_file, git_mutate


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


def _init_repo(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    _git(root, "init")
    _git(root, "config", "user.email", "t@example.com")
    _git(root, "config", "user.name", "tester")


def _write_numbered(path: Path, *, crlf: bool) -> None:
    lines = [f"line {i}\n" for i in range(1, 31)]
    lines[1] = "line 2 original\n"
    lines[27] = "line 28 original\n"
    raw = "".join(lines).encode("utf-8")
    if crlf:
        raw = raw.replace(b"\n", b"\r\n")
    path.write_bytes(raw)


def _edit_both_hunks(path: Path) -> None:
    raw = path.read_bytes()
    raw = raw.replace(b"line 2 original", b"line 2 MODIFIED_HUNK_1")
    raw = raw.replace(b"line 28 original", b"line 28 MODIFIED_HUNK_2")
    path.write_bytes(raw)


def _split_hunks(diff: str) -> tuple[list[str], list[list[str]]]:
    """Mirror desktop_ui splitDiffHunks / buildHunkPatch."""
    lines = diff.split("\n")
    header: list[str] = []
    hunks: list[list[str]] = []
    current: list[str] | None = None
    for line in lines:
        if line.startswith(("diff ", "index ", "--- ", "+++ ")):
            if current is None:
                header.append(line)
            else:
                current.append(line)
            continue
        if line.startswith("@@"):
            current = [line]
            hunks.append(current)
            continue
        if current is not None:
            current.append(line)
        else:
            header.append(line)
    return header, hunks


def _build_hunk_patch(header: list[str], hunk: list[str]) -> str:
    return "\n".join([*header, *hunk]) + "\n"


def _diff_text(root: Path, rel: str) -> str:
    out = subprocess.check_output(["git", "diff", "--", rel], cwd=root)
    return out.decode("utf-8", errors="replace")


@pytest.mark.parametrize("crlf", [False, True], ids=["lf", "crlf"])
def test_hunk_stage_unstage_revert_only_selected_block(tmp_path: Path, crlf: bool) -> None:
    root = tmp_path / ("repo-crlf" if crlf else "repo-lf")
    _init_repo(root)
    target = root / ("multi_hunk.txt" if crlf else "lf_hunk.txt")
    _write_numbered(target, crlf=crlf)
    _git(root, "add", target.name)
    _git(root, "commit", "-m", "init")
    _edit_both_hunks(target)

    diff = _diff_text(root, target.name)
    header, hunks = _split_hunks(diff)
    assert len(hunks) >= 2, diff
    patch1 = _build_hunk_patch(header, hunks[0])
    patch2 = _build_hunk_patch(header, hunks[1])

    # Reproduce Windows NamedTemporaryFile("w") newline translation failure mode.
    bad = tmp_path / "win-text.patch"
    with open(bad, "w", encoding="utf-8", newline="\r\n") as fh:
        fh.write(_normalize_patch_text(patch1))
    bad_apply = subprocess.run(
        ["git", "apply", "--cached", "--whitespace=nowarn", str(bad)],
        cwd=root,
        capture_output=True,
        text=True,
    )
    assert bad_apply.returncode != 0
    assert "patch does not apply" in (bad_apply.stderr or bad_apply.stdout)

    git_mutate(root, action="stage", paths=[], hunk=patch1)
    cached = subprocess.check_output(["git", "diff", "--cached"], cwd=root).decode("utf-8", errors="replace")
    assert "MODIFIED_HUNK_1" in cached
    assert "MODIFIED_HUNK_2" not in cached
    unstaged = subprocess.check_output(["git", "diff"], cwd=root).decode("utf-8", errors="replace")
    assert "MODIFIED_HUNK_2" in unstaged

    git_mutate(root, action="unstage", paths=[], hunk=patch1)
    cached2 = subprocess.check_output(["git", "diff", "--cached", "--stat"], cwd=root).decode()
    assert cached2.strip() == ""

    # Stage hunk2 then revert only hunk1 from worktree — hunk2 remains.
    git_mutate(root, action="stage", paths=[], hunk=patch2)
    git_mutate(root, action="revert", paths=[], hunk=patch1)
    body = target.read_bytes()
    assert b"MODIFIED_HUNK_1" not in body
    assert b"MODIFIED_HUNK_2" in body


def test_write_patch_file_is_binary_no_newline_translation(tmp_path: Path) -> None:
    text = "diff --git a/x b/x\n--- a/x\n+++ b/x\n@@ -1 +1 @@\n-a\n+b\n"
    path = _write_patch_file(text)
    try:
        raw = Path(path).read_bytes()
        assert b"\r\n" not in raw
        assert raw.endswith(b"\n")
        assert raw == text.encode("utf-8")
    finally:
        Path(path).unlink(missing_ok=True)


def test_stream_http_error_reads_body_not_resp_text(tmp_path: Path) -> None:
    settings = Settings(workdir=tmp_path, model="m", api_key="k", base_url="https://example.test/v1")
    client = OpenAICompatClient(settings)

    class FakeStreamResp:
        status_code = 400

        def read(self) -> bytes:
            return b'{"error":{"message":"tool calls not supported on free tier"}}'

        @property
        def text(self) -> str:
            raise httpx.ResponseNotRead(
                "Attempted to access streaming response content, without having called `read()`."
            )

        def iter_lines(self):
            if False:
                yield ""

    class BoomStream:
        def __enter__(self):
            return FakeStreamResp()

        def __exit__(self, *args):
            return False

    client.client = MagicMock()
    client.client.stream.return_value = BoomStream()

    with pytest.raises(LLMError) as ei:
        client.chat([{"role": "user", "content": "请用 write_file 创建文件"}])
    msg = str(ei.value)
    assert "HTTP 400" in msg
    assert "tool calls not supported" in msg
    assert "without having called" not in msg
    assert "ResponseNotRead" not in msg


def test_stream_success_still_parses_sse(tmp_path: Path) -> None:
    settings = Settings(workdir=tmp_path, model="m", api_key="k", base_url="https://example.test/v1")
    client = OpenAICompatClient(settings)

    class OkResp:
        status_code = 200

        def iter_lines(self):
            payload = {"choices": [{"delta": {"content": "你好"}}]}
            yield f"data: {json.dumps(payload)}"
            yield "data: [DONE]"

        def read(self) -> bytes:
            return b""

    class OkStream:
        def __enter__(self):
            return OkResp()

        def __exit__(self, *args):
            return False

    client.client = MagicMock()
    client.client.stream.return_value = OkStream()
    result = client.chat([{"role": "user", "content": "hi"}])
    assert result.content == "你好"
    assert result.tool_calls == []


def test_settings_dialog_css_no_horizontal_clip() -> None:
    root = Path(__file__).resolve().parents[1]
    css = (root / "src/lingshu/desktop_ui/app.css").read_text(encoding="utf-8")
    js = (root / "src/lingshu/desktop_ui/app.js").read_text(encoding="utf-8")
    html = (root / "src/lingshu/desktop_ui/index.html").read_text(encoding="utf-8")

    assert "#settings-dialog" in css
    assert "overflow-x: hidden" in css
    # Dialog itself must be widened; otherwise .settings-card at 820px overflows the 560px dialog.
    assert "max-width: min(820px, calc(100vw - 24px))" in css
    assert "width: min(820px, calc(100vw - 24px))" in css
    assert ".settings-card" in css
    assert "box-sizing: border-box" in css
    assert 'id="settings-dialog"' in html
    assert "通用" in html and "外观" in html and "连接" in html and "快捷键" in html

    # Error toasts must auto-dismiss (not sticky forever covering code review).
    assert "opts.sticky || error" not in js
    assert "const sticky = Boolean(opts.sticky);" in js
    assert "error ? 8000" in js or "error ? 6000" in js
