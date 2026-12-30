"""托管 Git Worktree：创建、隔离、移交本地、清理（Windows 无黑框）。"""

from __future__ import annotations

import logging
import os
import re
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any

from lingshu.procutil import windows_no_window_kwargs
from lingshu.textcodec import decode_text

_SLUG_RE = re.compile(r"[^a-zA-Z0-9._-]+")
_log = logging.getLogger("lingshu.worktree")


def normalize_fs_path(path: Path | str) -> Path:
    """规范化路径：expanduser / resolve / Windows normcase，便于跨盘符大小写比较。"""
    p = Path(path).expanduser()
    try:
        p = p.resolve()
    except OSError:
        p = p.absolute()
    # normcase 只影响比较；返回 Path 时保持 resolve 后的真实路径
    return p


def paths_equal(a: Path | str, b: Path | str) -> bool:
    try:
        left = os.path.normcase(str(normalize_fs_path(a)))
        right = os.path.normcase(str(normalize_fs_path(b)))
        return left == right
    except OSError:
        return False


def is_under_directory(child: Path | str, parent: Path | str) -> bool:
    try:
        c = Path(os.path.normcase(str(normalize_fs_path(child))))
        p = Path(os.path.normcase(str(normalize_fs_path(parent))))
        return c == p or p in c.parents
    except OSError:
        return False


def _git(args: list[str], *, cwd: Path | str | None = None, timeout: float = 60, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[bytes]:
    cmd = ["git", *args]
    kwargs: dict[str, Any] = {
        "capture_output": True,
        "timeout": timeout,
        **windows_no_window_kwargs(),
    }
    if cwd is not None:
        kwargs["cwd"] = str(normalize_fs_path(cwd))
    if env is not None:
        kwargs["env"] = env
    return subprocess.run(cmd, **kwargs)


def is_git_repo(path: Path | str) -> bool:
    p = normalize_fs_path(path)
    if not p.exists():
        return False
    try:
        # 优先 git -C，避免 Windows 上 cwd 编码/大小写问题
        completed = _git(["-C", str(p), "rev-parse", "--is-inside-work-tree"], timeout=20)
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return False
    out = decode_text(completed.stdout or b"").strip().lower()
    return completed.returncode == 0 and out.startswith("true")


def git_toplevel(path: Path | str) -> Path | None:
    p = normalize_fs_path(path)
    if not p.exists():
        return None
    try:
        completed = _git(["-C", str(p), "rev-parse", "--show-toplevel"], timeout=20)
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return None
    out = decode_text(completed.stdout or b"").strip()
    if completed.returncode != 0 or not out:
        return None
    return normalize_fs_path(out)


def current_branch(path: Path | str) -> str:
    p = normalize_fs_path(path)
    try:
        completed = _git(["-C", str(p), "rev-parse", "--abbrev-ref", "HEAD"], timeout=20)
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return "HEAD"
    out = decode_text(completed.stdout or b"").strip()
    return out or "HEAD"


def repo_slug(repo_root: Path) -> str:
    name = normalize_fs_path(repo_root).name or "repo"
    slug = _SLUG_RE.sub("-", name).strip("-._") or "repo"
    return slug[:80]


def worktrees_root() -> Path:
    return normalize_fs_path(Path.home() / ".lingshu" / "worktrees")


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
    root = git_toplevel(repo_root) or normalize_fs_path(repo_root)
    if not is_git_repo(root):
        raise ValueError("当前目录不是 Git 仓库，无法创建 Worktree")
    short = (thread_short_id or uuid.uuid4().hex[:8]).strip()[:16]
    path = managed_worktree_path(root, short)
    if path.exists():
        raise ValueError(f"Worktree 目录已存在：{path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    base = (base_branch or current_branch(root) or "HEAD").strip()
    branch = f"lingshu/{short}"
    completed = _git(["worktree", "add", "-b", branch, str(path), base], cwd=root, timeout=120)
    if completed.returncode != 0:
        err = (decode_text(completed.stderr or b"") or decode_text(completed.stdout or b"")).strip()
        raise RuntimeError(err or "git worktree add 失败")

    setup_log = ""
    if run_setup:
        setup_log = _run_setup_script(root, path)

    return {
        "ok": True,
        "path": str(normalize_fs_path(path)),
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


def remove_worktree(repo_root: Path, worktree_path: Path, *, force: bool = True, retries: int = 5) -> dict[str, Any]:
    root = git_toplevel(repo_root) or normalize_fs_path(repo_root)
    path = normalize_fs_path(worktree_path)
    last_err = ""
    for attempt in range(max(1, retries)):
        cmd = ["worktree", "remove", str(path)]
        if force:
            cmd.append("--force")
        completed = _git(cmd, cwd=root, timeout=120)
        if completed.returncode == 0:
            _git(["worktree", "prune"], cwd=root, timeout=60)
            if path.exists() and is_under_directory(path, worktrees_root()):
                import shutil

                shutil.rmtree(path, ignore_errors=True)
            return {"ok": True, "removed": str(path), "attempts": attempt + 1}

        last_err = (decode_text(completed.stderr or b"") or decode_text(completed.stdout or b"")).strip()
        _log.warning("git worktree remove failed (attempt %s): %s", attempt + 1, last_err)
        # Windows 文件锁：短暂退避后重试
        time.sleep(0.25 * (attempt + 1))
        if path.exists() and is_under_directory(path, worktrees_root()):
            import shutil

            try:
                shutil.rmtree(path)
                _git(["worktree", "prune"], cwd=root, timeout=60)
                if not path.exists():
                    return {
                        "ok": True,
                        "removed": str(path),
                        "attempts": attempt + 1,
                        "warning": last_err or "force-deleted managed directory",
                    }
            except OSError as exc:
                last_err = f"{last_err}; rmtree: {exc}".strip("; ")

    _git(["worktree", "prune"], cwd=root, timeout=60)
    if path.exists():
        raise RuntimeError(
            f"清理 Worktree 失败（可能仍有进程占用）：{path}\n{last_err or 'git worktree remove 失败'}"
        )
    return {"ok": True, "removed": str(path), "warning": last_err}


def handoff_to_local(
    repo_root: Path,
    worktree_path: Path,
    *,
    strategy: str = "merge",
) -> dict[str, Any]:
    """将 Worktree 分支改动安全应用到主本地仓库。冲突时返回清晰错误，绝不静默覆盖。"""
    root = git_toplevel(repo_root) or normalize_fs_path(repo_root)
    wt = normalize_fs_path(worktree_path)

    if not wt.exists():
        raise ValueError(f"Worktree 路径不存在：{wt}")
    if not is_git_repo(wt):
        # 二次尝试：不 resolve 的原始路径（Windows 盘符/junction）
        alt = Path(worktree_path).expanduser()
        if alt.exists() and is_git_repo(alt):
            wt = normalize_fs_path(alt)
        else:
            raise ValueError(f"Worktree 路径无效（不是 Git 工作树）：{wt}")

    branch = current_branch(wt)
    if not branch or branch == "HEAD":
        raise RuntimeError("无法解析 Worktree 分支名，拒绝移交")

    status = _git(["status", "--porcelain"], cwd=wt, timeout=30)
    dirty = bool(decode_text(status.stdout or b"").strip())
    if dirty:
        _git(["add", "-A"], cwd=wt, timeout=60)
        commit = _git(["commit", "-m", f"lingshu worktree handoff {branch}"], cwd=wt, timeout=60)
        if commit.returncode != 0 and "nothing to commit" not in decode_text(commit.stdout or b"").lower():
            env = {
                **os.environ,
                "GIT_AUTHOR_NAME": "Lingshu",
                "GIT_AUTHOR_EMAIL": "lingshu@local",
                "GIT_COMMITTER_NAME": "Lingshu",
                "GIT_COMMITTER_EMAIL": "lingshu@local",
            }
            commit = _git(
                ["commit", "-m", f"lingshu worktree handoff {branch}"],
                cwd=wt,
                timeout=60,
                env=env,
            )
            if commit.returncode != 0:
                raise RuntimeError(
                    "Worktree 有未提交改动且自动提交失败，请先在 Worktree 内提交后再移交："
                    + decode_text(commit.stderr or b"")[:500]
                )

    main_status = _git(["status", "--porcelain"], cwd=root, timeout=30)
    if decode_text(main_status.stdout or b"").strip():
        raise RuntimeError(
            "主本地仓库工作区不干净，拒绝静默覆盖。请先提交或暂存本地改动后再「移交到本地」。"
        )

    if strategy not in {"merge", "cherry-pick"}:
        strategy = "merge"

    if strategy == "merge":
        completed = _git(
            ["merge", "--no-ff", branch, "-m", f"Merge worktree {branch} via Lingshu"],
            cwd=root,
            timeout=120,
        )
    else:
        completed = _git(["cherry-pick", branch], cwd=root, timeout=120)

    out = decode_text(completed.stdout or b"") + decode_text(completed.stderr or b"")
    if completed.returncode != 0:
        if strategy == "merge":
            _git(["merge", "--abort"], cwd=root, timeout=30)
        else:
            _git(["cherry-pick", "--abort"], cwd=root, timeout=30)
        raise RuntimeError(
            "移交到本地时发生冲突，已中止合并，未覆盖本地文件。\n" + out.strip()[:2000]
        )
    return {
        "ok": True,
        "branch": branch,
        "strategy": strategy,
        "output": out.strip()[:4000],
        "repo_root": str(root),
        "worktree_path": str(wt),
    }


def list_worktree_changes(worktree_path: Path) -> dict[str, Any]:
    wt = normalize_fs_path(worktree_path)
    if not wt.exists():
        raise RuntimeError(f"Worktree 路径不存在：{wt}")
    completed = _git(["status", "--short", "--branch"], cwd=wt, timeout=30)
    out = decode_text(completed.stdout or b"")
    if completed.returncode != 0:
        raise RuntimeError(decode_text(completed.stderr or b"") or "git status 失败")
    return {
        "ok": True,
        "branch": current_branch(wt),
        "status": out,
        "path": str(wt),
    }
