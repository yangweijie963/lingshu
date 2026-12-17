"""Windows pythonw：子进程必须带 CREATE_NO_WINDOW，避免弹黑框。"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from lingshu import workspace_diff as wd
from lingshu.procutil import windows_no_window_kwargs
from lingshu.tools import shell as shell_mod
from lingshu.tools.base import ToolContext
import lingshu.procutil as pu


def test_windows_no_window_kwargs_on_win32(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pu.sys, "platform", "win32")
    kwargs = pu.windows_no_window_kwargs()
    assert "creationflags" in kwargs
    assert kwargs["creationflags"] == getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)


def test_windows_no_window_kwargs_empty_elsewhere(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pu.sys, "platform", "linux")
    assert pu.windows_no_window_kwargs() == {}


def test_run_git_passes_creationflags_on_win32(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pu.sys, "platform", "win32")
    seen: dict[str, object] = {}

    class Result:
        returncode = 0
        stdout = b""
        stderr = b""

    def fake_run(*args, **kwargs):
        seen["kwargs"] = kwargs
        return Result()

    monkeypatch.setattr(subprocess, "run", fake_run)
    wd._run_git(tmp_path, ["status"])
    assert seen["kwargs"].get("creationflags") == getattr(
        subprocess, "CREATE_NO_WINDOW", 0x08000000
    )


def test_host_runner_passes_creationflags_on_win32(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pu.sys, "platform", "win32")

    class Result:
        returncode = 0
        stdout = b"ok\n"
        stderr = b""

    seen: dict[str, object] = {}

    def fake_run(*args, **kwargs):
        seen["kwargs"] = kwargs
        return Result()

    monkeypatch.setattr(subprocess, "run", fake_run)
    shell_mod._host_runner("echo ok", tmp_path, 5.0)
    assert seen["kwargs"].get("creationflags") == getattr(
        subprocess, "CREATE_NO_WINDOW", 0x08000000
    )


def test_git_tool_passes_creationflags_on_win32(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pu.sys, "platform", "win32")
    flags: list[object] = []

    class Result:
        def __init__(self, code: int = 0, out: bytes = b"/repo\n"):
            self.returncode = code
            self.stdout = out
            self.stderr = b""

    def fake_run(*args, **kwargs):
        flags.append(kwargs.get("creationflags"))
        argv = args[0] if args else kwargs.get("args")
        if isinstance(argv, list) and "rev-parse" in argv:
            return Result(0, b"/tmp/repo\n")
        return Result(0, b"")

    monkeypatch.setattr(subprocess, "run", fake_run)
    ctx = ToolContext(workdir=tmp_path, confirm_shell=False, auto_approve=True)
    shell_mod._git(ctx, ["status", "--short"])
    assert flags
    expected = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    assert all(f == expected for f in flags)


def test_app_js_skips_refresh_diff_on_initial_and_coalesces() -> None:
    root = Path(__file__).resolve().parents[1]
    js = (root / "src" / "lingshu" / "desktop_ui" / "app.js").read_text(encoding="utf-8")
    assert "diffRefreshInflight" in js
    assert "diffRefreshPending" in js
    assert (
        '!initial && (kind === "tool_result" || kind === "done" || kind === "interrupted")'
        in js
    )
    # 旧逻辑：无 initial 判断就 refreshDiff — 不应再出现
    assert (
        'if (kind === "tool_result" || kind === "done" || kind === "interrupted")'
        not in js
    )


def test_batched_diff_still_lists_modified_and_untracked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    nw = windows_no_window_kwargs()
    subprocess.run(["git", "init"], cwd=tmp_path, check=True, capture_output=True, **nw)
    subprocess.run(
        ["git", "config", "user.email", "t@example.com"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        **nw,
    )
    subprocess.run(
        ["git", "config", "user.name", "t"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        **nw,
    )
    (tmp_path / "a.txt").write_text("v1\n", encoding="utf-8")
    subprocess.run(
        ["git", "add", "a.txt"], cwd=tmp_path, check=True, capture_output=True, **nw
    )
    subprocess.run(
        ["git", "commit", "-m", "i"], cwd=tmp_path, check=True, capture_output=True, **nw
    )
    (tmp_path / "a.txt").write_text("v2\n", encoding="utf-8")
    (tmp_path / "b.txt").write_text("new\n", encoding="utf-8")

    calls: list[list[str]] = []
    real_run = subprocess.run

    def counting_run(argv, *args, **kwargs):
        if isinstance(argv, list) and argv and argv[0] == "git":
            calls.append(list(argv))
        return real_run(argv, *args, **kwargs)

    monkeypatch.setattr(subprocess, "run", counting_run)
    payload = wd.collect_workspace_diff(tmp_path)

    paths = {f["path"]: f for f in payload["files"]}
    assert "a.txt" in paths and "v2" in paths["a.txt"]["diff"]
    assert "b.txt" in paths and paths["b.txt"]["status"] == "untracked"
    # 批处理成功时不应再对每个 tracked 文件单独 diff HEAD -- path
    per_file = [
        c
        for c in calls
        if "diff" in c and "--" in c and c[-1] in {"a.txt", "b.txt"}
    ]
    assert per_file == []
