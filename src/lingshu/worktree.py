"""托管 Git Worktree：创建、隔离、移交本地、清理（Windows 无黑框）。"""

from __future__ import annotations

import re
import subprocess
import uuid
from pathlib import Path
from typing import Any

from lingshu.procutil import windows_no_window_kwargs
from lingshu.textcodec import decode_text

_SLUG_RE = re.compile(r"[^a-zA-Z0-9._-]+")


def is_git_repo(path: Path) -> bool:
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "--is-inside-work-tree"],
            cwd=str(path),
            capture_output=True,
            timeout=20,
            **windows_no_window_kwargs(),
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return False
    return completed.returncode == 0 and b"true" in (completed.stdout or b"").lower()


def git_toplevel(path: Path) -> Path | None:
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=str(path),
            capture_output=True,
            timeout=20,
            **windows_no_window_kwargs(),
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return None
    out = decode_text(completed.stdout or b"").strip()
    if completed.returncode != 0 or not out:
        return None
    return Path(out).resolve()


def current_branch(path: Path) -> str:
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=str(path),
            capture_output=True,
            timeout=20,
            **windows_no_window_kwargs(),
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return "HEAD"
    out = decode_text(completed.stdout or b"").strip()
    return out or "HEAD"


def repo_slug(repo_root: Path) -> str:
    name = repo_root.name or "repo"
    slug = _SLUG_RE.sub("-", name).strip("-._") or "repo"
    return slug[:80]


def worktrees_root() -> Path:
    return Path.home() / ".lingshu" / "worktrees"


def managed_worktree_path(repo_root: Path, thread_short_id: str) -> Path:
    return worktrees_root() / repo_slug(repo_root) / thread_short_id


def create_worktree(
    repo_root: Path,
    thread_short_id: str,
    *,
    base_branch: str | None = None,
    run_setup: bool = True,
) -> dict[str, Any]:
    """在 ~/.lingshu/worktrees/<repo>/<thread-id> 创建独立分支与检出。"""
    root = git_toplevel(repo_root) or Path(repo_root).resolve()
    if not is_git_repo(root):
        raise ValueError("当前目录不是 Git 仓库，无法创建 Worktree")
    short = (thread_short_id or uuid.uuid4().hex[:8]).strip()[:16]
    path = managed_worktree_path(root, short)
    if path.exists():
        raise ValueError(f"Worktree 目录已存在：{path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    base = (base_branch or current_branch(root) or "HEAD").strip()
    branch = f"lingshu/{short}"
    # git worktree add -b <branch> <path> <start-point>
    cmd = ["git", "worktree", "add", "-b", branch, str(path), base]
    completed = subprocess.run(
        cmd,
        cwd=str(root),
        capture_output=True,
        timeout=120,
        **windows_no_window_kwargs(),
    )
    if completed.returncode != 0:
        err = (decode_text(completed.stderr or b"") or decode_text(completed.stdout or b"")).strip()
        raise RuntimeError(err or "git worktree add 失败")

    setup_log = ""
    if run_setup:
        setup_log = _run_setup_script(root, path)

    return {
        "ok": True,
        "path": str(path),
        "branch": branch,
        "base_branch": base,
        "repo_root": str(root),
        "setup_log": setup_log[:4000],
    }


def _run_setup_script(repo_root: Path, worktree_path: Path) -> str:
    """读取可选 .lingshu/worktree-setup 或 .codex 初始化脚本并执行。"""
    candidates = [
        repo_root / ".lingshu" / "worktree-setup",
        repo_root / ".lingshu" / "worktree-setup.sh",
        repo_root / ".lingshu" / "worktree-setup.ps1",
        repo_root / ".lingshu" / "worktree-setup.bat",
        repo_root / ".codex" / "worktree-setup",
        repo_root / ".codex" / "setup.sh",
    ]
    script = next((p for p in candidates if p.is_file()), None)
    if script is None:
        return ""
    try:
        if script.suffix.lower() == ".ps1":
            cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)]
        elif script.suffix.lower() == ".bat":
            cmd = ["cmd", "/c", str(script)]
        else:
            cmd = ["bash", str(script)] if _has("bash") else ["sh", str(script)]
        completed = subprocess.run(
            cmd,
            cwd=str(worktree_path),
            capture_output=True,
            timeout=300,
            **windows_no_window_kwargs(),
        )
        out = decode_text(completed.stdout or b"") + decode_text(completed.stderr or b"")
        return out.strip()
    except Exception as exc:
        return f"setup 跳过/失败：{exc}"


def _has(name: str) -> bool:
    from shutil import which

    return which(name) is not None


def remove_worktree(repo_root: Path, worktree_path: Path, *, force: bool = True) -> dict[str, Any]:
    root = git_toplevel(repo_root) or Path(repo_root).resolve()
    path = Path(worktree_path).resolve()
    cmd = ["git", "worktree", "remove", str(path)]
    if force:
        cmd.append("--force")
    completed = subprocess.run(
        cmd,
        cwd=str(root),
        capture_output=True,
        timeout=120,
        **windows_no_window_kwargs(),
    )
    err = (decode_text(completed.stderr or b"") or decode_text(completed.stdout or b"")).strip()
    if completed.returncode != 0:
        # 目录可能已不在 worktree 列表：尝试直接删除托管目录
        if path.exists() and str(path).startswith(str(worktrees_root())):
            import shutil

            shutil.rmtree(path, ignore_errors=True)
            return {"ok": True, "removed": str(path), "warning": err}
        raise RuntimeError(err or "git worktree remove 失败")
    return {"ok": True, "removed": str(path)}


def handoff_to_local(
    repo_root: Path,
    worktree_path: Path,
    *,
    strategy: str = "merge",
) -> dict[str, Any]:
    """将 Worktree 分支改动安全应用到主本地仓库。冲突时返回清晰错误，绝不静默覆盖。"""
    root = git_toplevel(repo_root) or Path(repo_root).resolve()
    wt = Path(worktree_path).resolve()
    if not is_git_repo(wt):
        raise ValueError("Worktree 路径无效")
    branch = current_branch(wt)
    # 确保 worktree 工作区干净或至少已提交？允许未提交：先提示 status
    status = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=str(wt),
        capture_output=True,
        timeout=30,
        **windows_no_window_kwargs(),
    )
    dirty = bool(decode_text(status.stdout or b"").strip())
    if dirty:
        # 自动在 worktree 提交暂存改动到临时提交，便于 merge
        subprocess.run(
            ["git", "add", "-A"],
            cwd=str(wt),
            capture_output=True,
            timeout=60,
            **windows_no_window_kwargs(),
        )
        commit = subprocess.run(
            ["git", "commit", "-m", f"lingshu worktree handoff {branch}"],
            cwd=str(wt),
            capture_output=True,
            timeout=60,
            **windows_no_window_kwargs(),
        )
        if commit.returncode != 0 and "nothing to commit" not in decode_text(commit.stdout or b"").lower():
            # 可能无用户配置；用环境变量允许本地 commit
            env = {**__import__("os").environ, "GIT_AUTHOR_NAME": "Lingshu", "GIT_AUTHOR_EMAIL": "lingshu@local",
                   "GIT_COMMITTER_NAME": "Lingshu", "GIT_COMMITTER_EMAIL": "lingshu@local"}
            commit = subprocess.run(
                ["git", "commit", "-m", f"lingshu worktree handoff {branch}", "--allow-empty-message", "-m", f"lingshu worktree handoff {branch}"],
                cwd=str(wt),
                capture_output=True,
                timeout=60,
                env=env,
                **windows_no_window_kwargs(),
            )
            if commit.returncode != 0:
                raise RuntimeError(
                    "Worktree 有未提交改动且自动提交失败，请先在 Worktree 内提交后再移交："
                    + decode_text(commit.stderr or b"")[:500]
                )

    # 主仓库：检查是否干净
    main_status = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=str(root),
        capture_output=True,
        timeout=30,
        **windows_no_window_kwargs(),
    )
    if decode_text(main_status.stdout or b"").strip():
        raise RuntimeError(
            "主本地仓库工作区不干净，拒绝静默覆盖。请先提交或暂存本地改动后再「移交到本地」。"
        )

    if strategy not in {"merge", "cherry-pick"}:
        strategy = "merge"

    if strategy == "merge":
        completed = subprocess.run(
            ["git", "merge", "--no-ff", branch, "-m", f"Merge worktree {branch} via Lingshu"],
            cwd=str(root),
            capture_output=True,
            timeout=120,
            **windows_no_window_kwargs(),
        )
    else:
        completed = subprocess.run(
            ["git", "cherry-pick", branch],
            cwd=str(root),
            capture_output=True,
            timeout=120,
            **windows_no_window_kwargs(),
        )

    out = decode_text(completed.stdout or b"") + decode_text(completed.stderr or b"")
    if completed.returncode != 0:
        # 中止冲突合并，保持主仓可工作
        if strategy == "merge":
            subprocess.run(
                ["git", "merge", "--abort"],
                cwd=str(root),
                capture_output=True,
                timeout=30,
                **windows_no_window_kwargs(),
            )
        else:
            subprocess.run(
                ["git", "cherry-pick", "--abort"],
                cwd=str(root),
                capture_output=True,
                timeout=30,
                **windows_no_window_kwargs(),
            )
        raise RuntimeError(
            "移交到本地时发生冲突，已中止合并，未覆盖本地文件。\n" + out.strip()[:2000]
        )
    return {
        "ok": True,
        "branch": branch,
        "strategy": strategy,
        "output": out.strip()[:4000],
        "repo_root": str(root),
    }


def list_worktree_changes(worktree_path: Path) -> dict[str, Any]:
    wt = Path(worktree_path).resolve()
    completed = subprocess.run(
        ["git", "status", "--short", "--branch"],
        cwd=str(wt),
        capture_output=True,
        timeout=30,
        **windows_no_window_kwargs(),
    )
    out = decode_text(completed.stdout or b"")
    if completed.returncode != 0:
        raise RuntimeError(decode_text(completed.stderr or b"") or "git status 失败")
    return {
        "ok": True,
        "branch": current_branch(wt),
        "status": out,
        "path": str(wt),
    }
