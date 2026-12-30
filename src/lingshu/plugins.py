"""本地插件包管理：识别 .lingshu-plugin / .codex-plugin 清单并挂载 skills / mcp。"""

from __future__ import annotations

import json
import shutil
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
        return {"enabled": {}, "installed": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"enabled": {}, "installed": {}}
    if not isinstance(data, dict):
        return {"enabled": {}, "installed": {}}
    data.setdefault("enabled", {})
    data.setdefault("installed", {})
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
        shutil.rmtree(dest)
    shutil.copytree(src, dest)
    state = _load_state()
    state.setdefault("installed", {})[safe] = {
        "name": name,
        "path": str(dest),
        "imported_at": __import__("time").time(),
    }
    state.setdefault("enabled", {})[safe] = True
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
    _save_state(state)
    return {"ok": True, "id": plugin_id}


def _mount_plugin(plugin_dir: Path, *, enabled: bool) -> None:
    if not enabled:
        return
    # 挂载 skills → ~/.lingshu/skills/<plugin>-<skill>
    skills_dir = plugin_dir / "skills"
    if skills_dir.is_dir():
        for child in skills_dir.iterdir():
            if child.is_dir() and (child / "SKILL.md").is_file():
                try:
                    skills.import_skill_dir(child, user_level=True)
                except Exception:
                    pass
    # 挂载 .mcp.json → 用户 mcp 配置（加 plugin 前缀）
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


def _unmount_plugin(plugin_dir: Path) -> None:
    # 仅移除带插件前缀的 MCP；skills 保留用户可手动删
    prefix = f"{plugin_dir.name}__"
    user_path = mcp_client.lingshu_home() / "mcp.json"
    if not user_path.is_file():
        return
    try:
        data = json.loads(user_path.read_text(encoding="utf-8"))
        servers = data.get("mcpServers") or data.get("servers") or {}
    except (OSError, json.JSONDecodeError):
        return
    if not isinstance(servers, dict):
        return
    changed = False
    for key in list(servers):
        if str(key).startswith(prefix):
            servers.pop(key, None)
            changed = True
    if changed:
        mcp_client.save_user_mcp_config(servers)


def remount_enabled_plugins() -> None:
    for item in list_installed_plugins():
        if item.get("enabled"):
            path = Path(item["path"])
            if path.is_dir():
                _mount_plugin(path, enabled=True)
