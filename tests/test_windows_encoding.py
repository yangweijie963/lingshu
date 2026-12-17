"""Windows / GBK locale 文本解码：审阅 diff、read_file、shell 输出。"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from lingshu.textcodec import decode_text, decode_text_with_encoding, is_mostly_binary
from lingshu.tools.base import ToolContext, ToolRegistry
from lingshu.tools.files import register as register_files
from lingshu.tools.shell import _host_runner, register as register_shell
from lingshu.workspace_diff import collect_workspace_diff


CHINESE = "你好，世界！"


def _git_init(root: Path) -> None:
    subprocess.run(["git", "init"], cwd=root, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "enc@example.com"],
        cwd=root,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "enc"],
        cwd=root,
        check=True,
        capture_output=True,
    )


def test_utf8_bytes_misread_as_gbk_is_known_mojibake() -> None:
    """文档化用户实测乱码，防止回归误用 locale 解码。"""
    raw = CHINESE.encode("utf-8")
    assert raw.decode("gbk") == "浣犲ソ锛屼笘鐣岋紒"
    assert decode_text(raw) == CHINESE


def test_decode_prefers_utf8_then_gbk() -> None:
    assert decode_text(CHINESE.encode("utf-8")) == CHINESE
    text, enc = decode_text_with_encoding(CHINESE.encode("gbk"))
    assert text == CHINESE
    assert enc in {"gb18030", "cp936", "gbk"}


def test_binary_nul_detected() -> None:
    assert is_mostly_binary(b"abc\x00def")
    assert not is_mostly_binary(CHINESE.encode("utf-8"))


def test_untracked_utf8_chinese_diff_readable(tmp_path: Path) -> None:
    _git_init(tmp_path)
    (tmp_path / "utf8-review-check.txt").write_bytes(CHINESE.encode("utf-8") + b"\n")
    payload = collect_workspace_diff(tmp_path)
    assert payload["is_git"]
    entry = next(f for f in payload["files"] if f["path"] == "utf8-review-check.txt")
    assert entry["status"] == "untracked"
    assert CHINESE in entry["diff"]
    assert "浣犲ソ" not in entry["diff"]


def test_untracked_gbk_chinese_diff_readable(tmp_path: Path) -> None:
    _git_init(tmp_path)
    (tmp_path / "gbk-log.txt").write_bytes(CHINESE.encode("gbk") + b"\n")
    payload = collect_workspace_diff(tmp_path)
    entry = next(f for f in payload["files"] if f["path"] == "gbk-log.txt")
    assert CHINESE in entry["diff"]


def test_modified_utf8_tracked_diff_via_git(tmp_path: Path) -> None:
    _git_init(tmp_path)
    tracked = tmp_path / "tracked.txt"
    tracked.write_text("old\n", encoding="utf-8")
    subprocess.run(["git", "add", "tracked.txt"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "init"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )
    tracked.write_text(f"{CHINESE}\n", encoding="utf-8")
    payload = collect_workspace_diff(tmp_path)
    entry = next(f for f in payload["files"] if f["path"] == "tracked.txt")
    assert CHINESE in entry["diff"]


def test_read_file_accepts_gbk_text(tmp_path: Path) -> None:
    path = tmp_path / "app.log"
    path.write_bytes(f"ERR {CHINESE}\n".encode("gbk"))
    registry = ToolRegistry()
    register_files(registry)
    ctx = ToolContext(workdir=tmp_path, confirm_shell=False, auto_approve=True)
    raw = registry.execute(ctx, "read_file", {"path": "app.log"})
    data = json.loads(raw)
    assert data["ok"] is True
    assert CHINESE in data["content"]
    assert "无法按 UTF-8" not in raw


def test_read_file_still_rejects_nul_binary(tmp_path: Path) -> None:
    (tmp_path / "blob.bin").write_bytes(b"\x00\x01\x02\x03" * 10)
    registry = ToolRegistry()
    register_files(registry)
    ctx = ToolContext(workdir=tmp_path, confirm_shell=False, auto_approve=True)
    raw = registry.execute(ctx, "read_file", {"path": "blob.bin"})
    data = json.loads(raw)
    assert data["ok"] is False
    assert "二进制" in data["error"]


def test_host_runner_captures_bytes_not_text_locale(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """模拟 GBK locale：若误用 text=True+gbk，UTF-8 多字节会在 reader 线程炸。"""
    utf8_out = "ok 你好 😀\n".encode("utf-8")

    class Result:
        returncode = 0
        stdout = utf8_out
        stderr = b""

    def fake_run(*args, **kwargs):
        assert kwargs.get("text") is not True
        assert "encoding" not in kwargs
        return Result()

    monkeypatch.setattr(subprocess, "run", fake_run)
    code, out, err = _host_runner("echo test", tmp_path, 5.0)
    assert code == 0
    assert "你好" in out
    assert err == ""


def test_host_runner_decodes_gbk_console_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Result:
        returncode = 0
        stdout = CHINESE.encode("gbk") + b"\n"
        stderr = b""

    monkeypatch.setattr(subprocess, "run", lambda *a, **k: Result())
    _code, out, _err = _host_runner("echo", tmp_path, 5.0)
    assert out.strip() == CHINESE


def test_run_shell_tool_with_utf8_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Result:
        returncode = 0
        stdout = CHINESE.encode("utf-8") + b"\n"
        stderr = b""

    monkeypatch.setattr(subprocess, "run", lambda *a, **k: Result())
    registry = ToolRegistry()
    register_shell(registry)
    ctx = ToolContext(workdir=tmp_path, confirm_shell=False, auto_approve=True)
    raw = registry.execute(ctx, "run_shell", {"command": "echo hi"})
    data = json.loads(raw)
    assert data["ok"] is True
    assert CHINESE in data["stdout"]


def test_smoke_untracked_chinese_survives_even_if_locale_is_gbk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """即使 preferred encoding 被设成 gbk，审阅仍应读出 UTF-8 中文。"""
    monkeypatch.setattr("locale.getpreferredencoding", lambda do_setlocale=True: "gbk")
    _git_init(tmp_path)
    hello = tmp_path / "hello.txt"
    hello.write_bytes((CHINESE + "\n").encode("utf-8"))
    payload = collect_workspace_diff(tmp_path)
    entry = next(f for f in payload["files"] if f["path"] == "hello.txt")
    assert CHINESE in entry["diff"]
