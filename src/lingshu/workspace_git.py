"""工作区 Git 写操作：暂存 / 取消暂存 / 还原（文件级）。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from lingshu.workspace_diff import _git_toplevel, _run_git, collect_workspace_diff


def collect_scoped_diff(workdir: Path, scope: str = "all") -> dict[str, Any]:
    """按范围返回 diff：unstaged / staged / branch / all。"""
    scope = (scope or "all").strip().lower()
    if scope in {"", "all"}:
        return collect_workspace_diff(workdir)

    start = Path(workdir).expanduser().resolve()
    payload: dict[str, Any] = {
        "workdir": str(start),
        "is_git": False,
        "files": [],
        "error": None,
        "scope": scope,
    }
    root = _git_toplevel(start)
    if root is None:
        payload["error"] = "当前工作目录不是 git 仓库"
        return payload
    payload["is_git"] = True
    payload["git_root"] = str(root)

    if scope == "unstaged":
        code, out, err = _run_git(root, ["diff"])
        if code != 0 and not (out or "").strip():
            payload["error"] = (err or out or "git diff 失败").strip()
            return payload
        files = _files_from_diff_and_status(root, out or "", staged=False, include_untracked=True)
        payload["files"] = files
        return payload

    if scope == "staged":
        code, out, err = _run_git(root, ["diff", "--cached"])
        if code != 0 and not (out or "").strip():
            payload["error"] = (err or out or "git diff --cached 失败").strip()
            return payload
        files = _files_from_diff_and_status(root, out or "", staged=True, include_untracked=False)
        payload["files"] = files
        return payload

    if scope == "branch":
        base = _default_base_branch(root)
        if not base:
            payload["error"] = "无法确定主分支（main/master）"
            return payload
        payload["base_branch"] = base
        # 相对主分支 = 工作区（含已暂存）相对 base，不是仅已提交的 base...HEAD
        code, out, err = _run_git(root, ["diff", base])
        if code != 0 and not (out or "").strip():
            payload["error"] = (err or out or "相对主分支 diff 失败").strip()
            return payload
        files = _files_from_diff_and_status(root, out or "", staged=False, include_untracked=True)
        payload["files"] = files
        return payload

    payload["error"] = f"未知 scope：{scope}"
    return payload


def git_mutate(workdir: Path, *, action: str, paths: list[str], hunk: str | None = None) -> dict[str, Any]:
    """执行 stage / unstage / revert。"""
    action = (action or "").strip().lower()
    rels = [str(p).strip().replace("\\", "/") for p in (paths or []) if str(p).strip()]
    if not rels and not (hunk or "").strip():
        raise ValueError("缺少 paths")
    root = _git_toplevel(Path(workdir).expanduser().resolve())
    if root is None:
        raise ValueError("当前工作目录不是 git 仓库")

    if hunk and action in {"stage", "unstage", "revert"}:
        return _apply_hunk(root, action=action, hunk=hunk)

    if action == "stage":
        code, out, err = _run_git(root, ["add", "--", *rels])
        if code != 0:
            raise ValueError((err or out or "git add 失败").strip())
    elif action == "unstage":
        code, out, err = _run_git(root, ["restore", "--staged", "--", *rels])
        if code != 0:
            # 旧 git 回退
            code2, out2, err2 = _run_git(root, ["reset", "HEAD", "--", *rels])
            if code2 != 0:
                raise ValueError((err2 or err or out or "取消暂存失败").strip())
    elif action == "revert":
        # 先取消暂存再还原工作区，尽量恢复到 HEAD
        _run_git(root, ["restore", "--staged", "--", *rels])
        code, out, err = _run_git(root, ["restore", "--worktree", "--source=HEAD", "--", *rels])
        if code != 0:
            code2, out2, err2 = _run_git(root, ["checkout", "HEAD", "--", *rels])
            if code2 != 0:
                # 未跟踪新文件：删除
                for rel in rels:
                    path = (root / rel).resolve()
                    try:
                        path.relative_to(root)
                    except ValueError as exc:
                        raise ValueError(f"路径越界：{rel}") from exc
                    if path.is_file():
                        path.unlink()
                    elif path.is_dir():
                        raise ValueError(f"拒绝还原目录：{rel}")
                return {"ok": True, "action": action, "paths": rels, "note": "已删除未跟踪文件"}
            # checkout 成功
        # also clean untracked if still present as untracked-only
    else:
        raise ValueError(f"未知 action：{action}")
    return {"ok": True, "action": action, "paths": rels}


def _normalize_patch_text(hunk: str) -> str:
    """Preserve CRLF-in-content from git diff; ensure a trailing newline.

    Do not rewrite line endings: Windows text-mode writes used to turn LF patches
    into CRLF (and CRLF-content patches into CRCRLF), which makes git apply fail
    with ``patch does not apply`` for both LF and CRLF working-tree files.
    """
    text = hunk.replace("\0", "")
    if not text.endswith("\n"):
        text += "\n"
    return text


def _write_patch_file(text: str) -> str:
    """Write patch bytes without newline translation (critical on Windows)."""
    import tempfile

    fd, patch_path = tempfile.mkstemp(prefix="lingshu-hunk-", suffix=".patch")
    try:
        with open(fd, "wb") as fh:
            fh.write(text.encode("utf-8"))
    except Exception:
        try:
            Path(patch_path).unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return patch_path


def _git_apply_variants(root: Path, *, reverse: bool, cached: bool, patch_path: str) -> tuple[int, str, str]:
    """Try common git-apply flag combinations until one succeeds."""
    base = ["apply"]
    if cached:
        base.append("--cached")
    if reverse:
        base.append("--reverse")
    attempts = [
        [*base, "--whitespace=nowarn", patch_path],
        [*base, "--unidiff-zero", "--whitespace=nowarn", patch_path],
        [*base, patch_path],
        [*base, "--unidiff-zero", patch_path],
    ]
    last = (1, "", "git apply 失败")
    for args in attempts:
        code, out, err = _run_git(root, args)
        last = (code, out, err)
        if code == 0:
            return last
    return last


def _apply_hunk(root: Path, *, action: str, hunk: str) -> dict[str, Any]:
    text = _normalize_patch_text(hunk)
    # git apply 需要完整 diff --git 头；若只有 @@ 块则尽力应用
    patch_path = _write_patch_file(text)
    try:
        if action == "stage":
            code, out, err = _git_apply_variants(root, reverse=False, cached=True, patch_path=patch_path)
        elif action == "unstage":
            code, out, err = _git_apply_variants(root, reverse=True, cached=True, patch_path=patch_path)
        elif action == "revert":
            # 还原工作区该块
            code, out, err = _git_apply_variants(root, reverse=True, cached=False, patch_path=patch_path)
        else:
            raise ValueError(f"未知 action：{action}")
        if code != 0:
            raise ValueError((err or out or "git apply 失败").strip())
    finally:
        try:
            Path(patch_path).unlink(missing_ok=True)
        except OSError:
            pass
    return {"ok": True, "action": action, "hunk": True}


def _default_base_branch(root: Path) -> str | None:
    for name in ("main", "master"):
        code, _out, _err = _run_git(root, ["rev-parse", "--verify", name])
        if code == 0:
            return name
    code, out, _err = _run_git(root, ["symbolic-ref", "refs/remotes/origin/HEAD"])
    if code == 0:
        ref = (out or "").strip()
        if ref.startswith("refs/remotes/origin/"):
            return ref.split("/")[-1]
    return None


def _files_from_diff_and_status(
    root: Path,
    diff_text: str,
    *,
    staged: bool,
    include_untracked: bool,
) -> list[dict[str, Any]]:
    from lingshu.workspace_diff import _split_unified_diffs, _untracked_diff

    chunks = _split_unified_diffs(diff_text or "")
    files: list[dict[str, Any]] = []
    seen: set[str] = set()
    for path, diff in chunks.items():
        seen.add(path)
        files.append({"path": path, "status": "modified", "staged": staged, "diff": diff})
    if include_untracked:
        code, out, _err = _run_git(root, ["status", "--porcelain=v1", "-uall"])
        if code == 0:
            for line in (out or "").splitlines():
                if len(line) < 4:
                    continue
                if line[0] == "?" or line[1] == "?":
                    path = line[3:].strip()
                    if " -> " in path:
                        path = path.split(" -> ", 1)[1].strip()
                    if path and path not in seen:
                        files.append(
                            {
                                "path": path,
                                "status": "untracked",
                                "staged": False,
                                "diff": _untracked_diff(root, path),
                            }
                        )
                        seen.add(path)
    return files[:200]
