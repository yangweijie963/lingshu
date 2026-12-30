"""Phase 2A：Worktree 创建/清理与计划模式会话字段。"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from lingshu.config import Settings
from lingshu.hub import LingshuHub
from lingshu.procutil import windows_no_window_kwargs
from lingshu.worktree import create_worktree, is_git_repo, remove_worktree


def _git_init(repo: Path) -> None:
    subprocess.run(["git", "init"], cwd=str(repo), check=True, capture_output=True, **windows_no_window_kwargs())
    subprocess.run(
        ["git", "config", "user.email", "test@lingshu.local"],
        cwd=str(repo),
        check=True,
        capture_output=True,
        **windows_no_window_kwargs(),
    )
    subprocess.run(
        ["git", "config", "user.name", "Lingshu Test"],
        cwd=str(repo),
        check=True,
        capture_output=True,
        **windows_no_window_kwargs(),
    )
    (repo / "README.md").write_text("hi\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=str(repo), check=True, capture_output=True, **windows_no_window_kwargs())
    subprocess.run(
        ["git", "commit", "-m", "init"],
        cwd=str(repo),
        check=True,
        capture_output=True,
        **windows_no_window_kwargs(),
    )


def test_worktree_create_and_remove(tmp_path: Path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git_init(repo)
    assert is_git_repo(repo)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr("pathlib.Path.home", lambda: home)
    info = create_worktree(repo, "abc12345", run_setup=False)
    assert Path(info["path"]).is_dir()
    assert (Path(info["path"]) / "README.md").is_file()
    remove_worktree(repo, Path(info["path"]), force=True)
    assert not Path(info["path"]).exists()


def test_hub_worktree_thread_and_plan_mode(tmp_path: Path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git_init(repo)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr("pathlib.Path.home", lambda: home)

    settings = Settings(workdir=repo, api_key="test")
    hub = LingshuHub(
        settings,
        mock=True,
        threads_path=tmp_path / "threads.json",
        pairing=__import__("lingshu.pairing", fromlist=["PairingStore"]).PairingStore(
            path=tmp_path / "pairing.json"
        ),
    )
    local = hub.create_thread("local")
    assert local.get("worktree") is False
    wt = hub.create_thread("wt", mode="worktree", run_setup=False)
    assert wt.get("worktree") is True
    assert wt.get("worktree_branch")
    assert Path(wt["worktree_path"]).is_dir()

    hub.set_plan_mode(wt["id"], True)
    detail = hub.get_thread(wt["id"])
    assert detail["plan_mode"] is True

    # 非 git 目录不能建 worktree
    bare = tmp_path / "bare"
    bare.mkdir()
    hub.settings.workdir = bare
    with pytest.raises(ValueError):
        hub.create_thread("x", mode="worktree")
