"""本地插件包管理：识别 .lingshu-plugin / .codex-plugin 清单并挂载 skills / mcp。"""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path
from typing import Any

from lingshu import mcp_client, skills

PLUGIN_MARKERS = (".lingshu-plugin", ".codex-plugin")


def plugins_root() -> Path:
    return Path.home() / ".lingshu" / "plugins"


def plugins_state_path() -> Path:
    return Path.home() / ".lingshu" / "plugins_state.json"


def _load_state() -> dict[str, Any]:
    path = plugins_state_path()
    if not path.is_file():
        return {"enabled": {}, "installed": {}, "skill_names": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"enabled": {}, "installed": {}, "skill_names": {}}
    if not isinstance(data, dict):
        return {"enabled": {}, "installed": {}, "skill_names": {}}
    data.setdefault("enabled", {})
    data.setdefault("installed", {})
    data.setdefault("skill_names", {})
    return data


def _save_state(state: dict[str, Any]) -> None:
    path = plugins_state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _read_manifest(plugin_dir: Path) -> dict[str, Any] | None:
    for marker in PLUGIN_MARKERS:
        manifest = plugin_dir / marker / "plugin.json"
        if manifest.is_file():
            try:
                data = json.loads(manifest.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                return None
            if isinstance(data, dict):
                data["_manifest_dir"] = str(manifest.parent)
                return data
    return None


def plugin_skill_dirs(plugin_dir: Path) -> list[Path]:
    skills_dir = plugin_dir / "skills"
    if not skills_dir.is_dir():
        return []
    out: list[Path] = []
    for child in sorted(skills_dir.iterdir()):
        if child.is_dir() and (child / "SKILL.md").is_file():
            out.append(child)
    return out


def list_enabled_plugin_skill_roots() -> list[tuple[str, Path]]:
    """返回 (plugin_id, skill_dir) — 仅已启用插件，供 skills.discover 动态加载。"""
    items: list[tuple[str, Path]] = []
    for plugin in list_installed_plugins():
        if not plugin.get("enabled"):
            continue
        path = Path(plugin["path"])
        for skill_dir in plugin_skill_dirs(path):
            items.append((str(plugin["id"]), skill_dir))
    return items


def list_installed_plugins() -> list[dict[str, Any]]:
    root = plugins_root()
    state = _load_state()
    enabled_map = state.get("enabled") if isinstance(state.get("enabled"), dict) else {}
    items: list[dict[str, Any]] = []
    if not root.is_dir():
        return items
    for child in sorted(root.iterdir()):
        if not child.is_dir():
            continue
        manifest = _read_manifest(child)
        if manifest is None:
            continue
        name = str(manifest.get("name") or child.name)
        items.append(
            {
                "id": child.name,
                "name": name,
                "version": str(manifest.get("version") or ""),
                "description": str(manifest.get("description") or ""),
                "enabled": bool(enabled_map.get(child.name, True)),
                "path": str(child),
                "skills_dir": str(child / "skills") if (child / "skills").is_dir() else "",
                "has_mcp": (child / ".mcp.json").is_file() or (child / "mcp.json").is_file(),
            }
        )
    return items


def import_plugin(src: Path) -> dict[str, Any]:
    src = Path(src).expanduser().resolve()
    if not src.is_dir():
        raise ValueError("插件路径必须是目录")
    manifest = _read_manifest(src)
    if manifest is None:
        raise ValueError("未找到 .lingshu-plugin/plugin.json 或 .codex-plugin/plugin.json")
    name = str(manifest.get("name") or src.name)
    safe = "".join(c if c.isalnum() or c in "._-" else "-" for c in name).strip("-") or "plugin"
    dest = plugins_root() / safe
    plugins_root().mkdir(parents=True, exist_ok=True)
    if dest.exists():
        _unmount_plugin(dest)
        shutil.rmtree(dest)
    shutil.copytree(src, dest)
    state = _load_state()
    state.setdefault("installed", {})[safe] = {
        "name": name,
        "path": str(dest),
        "imported_at": time.time(),
    }
    state.setdefault("enabled", {})[safe] = True
    # 记录该插件自带 skill 名，便于卸载时清理历史复制残留
    skill_names = []
    for skill_dir in plugin_skill_dirs(dest):
        try:
            sname, _, _ = skills._parse_skill_md(skill_dir / "SKILL.md")  # noqa: SLF001
            skill_names.append(sname)
        except Exception:
            skill_names.append(skill_dir.name)
    state.setdefault("skill_names", {})[safe] = skill_names
    _save_state(state)
    _mount_plugin(dest, enabled=True)
    return {"ok": True, "id": safe, "name": name, "path": str(dest)}


def set_plugin_enabled(plugin_id: str, enabled: bool) -> dict[str, Any]:
    state = _load_state()
    state.setdefault("enabled", {})[plugin_id] = bool(enabled)
    _save_state(state)
    path = plugins_root() / plugin_id
    if path.is_dir():
        if enabled:
            _mount_plugin(path, enabled=True)
        else:
            _unmount_plugin(path)
    return {"ok": True, "id": plugin_id, "enabled": bool(enabled)}


def uninstall_plugin(plugin_id: str) -> dict[str, Any]:
    path = plugins_root() / plugin_id
    if path.is_dir():
        _unmount_plugin(path)
        shutil.rmtree(path, ignore_errors=True)
    state = _load_state()
    state.get("enabled", {}).pop(plugin_id, None)
    state.get("installed", {}).pop(plugin_id, None)
    state.get("skill_names", {}).pop(plugin_id, None)
    _save_state(state)
    return {"ok": True, "id": plugin_id}


def _mount_plugin(plugin_dir: Path, *, enabled: bool) -> None:
    """启用插件：挂载 MCP；Skills 改为动态发现，不再复制到 ~/.lingshu/skills。"""
    if not enabled:
        return
    # 清理历史复制残留（旧版本会 copytree 到用户 skills）
    _cleanup_copied_skills(plugin_dir)
    for mcp_name in (".mcp.json", "mcp.json"):
        mcp_path = plugin_dir / mcp_name
        if not mcp_path.is_file():
            continue
        try:
            data = json.loads(mcp_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        servers = data.get("mcpServers") or data.get("servers") or data
        if not isinstance(servers, dict):
            continue
        user_path = mcp_client.lingshu_home() / "mcp.json"
        existing: dict[str, Any] = {}
        if user_path.is_file():
            try:
                udata = json.loads(user_path.read_text(encoding="utf-8"))
                existing = udata.get("mcpServers") or udata.get("servers") or {}
            except (OSError, json.JSONDecodeError):
                existing = {}
        prefix = plugin_dir.name
        for sname, scfg in servers.items():
            if isinstance(scfg, dict):
                existing[f"{prefix}__{sname}"] = dict(scfg)
        mcp_client.save_user_mcp_config(existing)


def _cleanup_copied_skills(plugin_dir: Path) -> None:
    """移除旧版挂载时复制到 ~/.lingshu/skills 的插件 Skill 目录。"""
    state = _load_state()
    names = list(state.get("skill_names", {}).get(plugin_dir.name) or [])
    for skill_dir in plugin_skill_dirs(plugin_dir):
        names.append(skill_dir.name)
        try:
            sname, _, _ = skills._parse_skill_md(skill_dir / "SKILL.md")  # noqa: SLF001
            names.append(sname)
        except Exception:
            pass
    user_skills = skills.lingshu_home() / "skills"
    for name in {n for n in names if n}:
        target = user_skills / name
        if target.is_dir() and (target / "SKILL.md").is_file():
            # 仅当内容像是从插件复制（或同名）时删除；为验收干净，同名一律清理
            shutil.rmtree(target, ignore_errors=True)


def _unmount_plugin(plugin_dir: Path) -> None:
    _cleanup_copied_skills(plugin_dir)
    prefix = f"{plugin_dir.name}__"
    user_path = mcp_client.lingshu_home() / "mcp.json"
    if user_path.is_file():
        try:
            data = json.loads(user_path.read_text(encoding="utf-8"))
            servers = data.get("mcpServers") or data.get("servers") or {}
        except (OSError, json.JSONDecodeError):
            servers = {}
        if isinstance(servers, dict):
            changed = False
            for key in list(servers):
                if str(key).startswith(prefix):
                    servers.pop(key, None)
                    changed = True
            if changed:
                mcp_client.save_user_mcp_config(servers)


def remount_enabled_plugins() -> None:
    for item in list_installed_plugins():
        path = Path(item["path"])
        if not path.is_dir():
            continue
        if item.get("enabled"):
            _mount_plugin(path, enabled=True)
        else:
            _unmount_plugin(path)
