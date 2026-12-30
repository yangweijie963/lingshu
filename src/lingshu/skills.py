"""Skills 发现与管理（兼容开放 Agent Skills / Codex skills 布局）。"""

from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

_FRONT_MATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n(.*)$", re.S)


@dataclass
class SkillInfo:
    name: str
    description: str
    path: Path
    source: str  # user | project | codex-user | codex-project | agents_md | plugin
    enabled: bool = True
    body: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "path": str(self.path),
            "source": self.source,
            "enabled": self.enabled,
            "body_preview": (self.body or "")[:500],
        }


def lingshu_home() -> Path:
    return Path.home() / ".lingshu"


def skills_state_path() -> Path:
    return lingshu_home() / "skills_state.json"


def load_enabled_map() -> dict[str, bool]:
    path = skills_state_path()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    enabled = data.get("enabled")
    if isinstance(enabled, dict):
        return {str(k): bool(v) for k, v in enabled.items()}
    return {}


def save_enabled_map(enabled: dict[str, bool]) -> None:
    lingshu_home().mkdir(parents=True, exist_ok=True)
    payload = {"enabled": enabled}
    path = skills_state_path()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _parse_skill_md(path: Path) -> tuple[str, str, str]:
    text = path.read_text(encoding="utf-8", errors="replace")
    name = path.parent.name
    description = ""
    body = text
    m = _FRONT_MATTER_RE.match(text)
    if m:
        fm, body = m.group(1), m.group(2)
        for line in fm.splitlines():
            if ":" not in line:
                continue
            k, v = line.split(":", 1)
            k = k.strip().lower()
            v = v.strip().strip("\"'")
            if k == "name" and v:
                name = v
            elif k in {"description", "desc", "summary"} and v:
                description = v
    if not description:
        for line in body.splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                description = line[:200]
                break
            if line.startswith("#"):
                description = line.lstrip("#").strip()[:200]
                break
    return name, description, body


def _scan_dir(root: Path, source: str) -> list[SkillInfo]:
    results: list[SkillInfo] = []
    if not root.is_dir():
        return results
    for child in sorted(root.iterdir()):
        if not child.is_dir():
            continue
        skill_md = child / "SKILL.md"
        if not skill_md.is_file():
            continue
        try:
            name, desc, body = _parse_skill_md(skill_md)
        except OSError:
            continue
        results.append(
            SkillInfo(name=name, description=desc, path=skill_md, source=source, body=body)
        )
    return results


def discover_skills(workdir: Path | None = None) -> list[SkillInfo]:
    work = Path(workdir).expanduser().resolve() if workdir else Path.cwd()
    enabled_map = load_enabled_map()
    found: list[SkillInfo] = []
    found.extend(_scan_dir(lingshu_home() / "skills", "user"))
    found.extend(_scan_dir(Path.home() / ".codex" / "skills", "codex-user"))
    found.extend(_scan_dir(work / ".lingshu" / "skills", "project"))
    found.extend(_scan_dir(work / ".codex" / "skills", "codex-project"))

    # 已启用插件目录内的 skills/ 动态加载（停用/卸载后立即消失，无需复制）
    try:
        from lingshu import plugins as _plugins

        for _plugin_id, skill_dir in _plugins.list_enabled_plugin_skill_roots():
            skill_md = skill_dir / "SKILL.md"
            if not skill_md.is_file():
                continue
            try:
                name, desc, body = _parse_skill_md(skill_md)
            except OSError:
                continue
            found.append(
                SkillInfo(
                    name=name,
                    description=desc,
                    path=skill_md,
                    source="plugin",
                    body=body,
                )
            )
    except Exception:
        pass

    agents = work / "AGENTS.md"
    if agents.is_file():
        try:
            body = agents.read_text(encoding="utf-8", errors="replace")
            found.append(
                SkillInfo(
                    name="AGENTS",
                    description="工作区 AGENTS.md 指南",
                    path=agents,
                    source="agents_md",
                    body=body,
                )
            )
        except OSError:
            pass

    # 去重：同名优先 user/project lingshu 源；plugin 次之
    priority = {"user": 0, "project": 1, "plugin": 2, "codex-user": 3, "codex-project": 4, "agents_md": 5}
    by_name: dict[str, SkillInfo] = {}
    for skill in found:
        key = skill.name.lower()
        prev = by_name.get(key)
        if prev is None or priority.get(skill.source, 9) < priority.get(prev.source, 9):
            skill.enabled = enabled_map.get(skill.name, enabled_map.get(key, True))
            by_name[key] = skill
    return sorted(by_name.values(), key=lambda s: s.name.lower())


def set_skill_enabled(name: str, enabled: bool) -> dict[str, Any]:
    m = load_enabled_map()
    m[name] = bool(enabled)
    save_enabled_map(m)
    return {"ok": True, "name": name, "enabled": bool(enabled)}


def import_skill_dir(src: Path, *, user_level: bool = True, workdir: Path | None = None) -> dict[str, Any]:
    src = Path(src).expanduser().resolve()
    skill_md = src / "SKILL.md" if src.is_dir() else src
    if skill_md.name != "SKILL.md":
        if (src / "SKILL.md").is_file():
            skill_md = src / "SKILL.md"
        else:
            raise ValueError("Skill 目录需包含 SKILL.md")
    name, desc, _body = _parse_skill_md(skill_md)
    dest_root = lingshu_home() / "skills" if user_level else (Path(workdir or Path.cwd()) / ".lingshu" / "skills")
    dest = dest_root / name
    dest_root.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(skill_md.parent, dest)
    return {"ok": True, "name": name, "description": desc, "path": str(dest / "SKILL.md")}


def create_skill(name: str, description: str = "", *, body: str = "", user_level: bool = True, workdir: Path | None = None) -> dict[str, Any]:
    name = re.sub(r"[^a-zA-Z0-9._-]+", "-", (name or "").strip()).strip("-") or "skill"
    dest_root = lingshu_home() / "skills" if user_level else (Path(workdir or Path.cwd()) / ".lingshu" / "skills")
    dest = dest_root / name
    dest.mkdir(parents=True, exist_ok=True)
    content = (
        f"---\nname: {name}\ndescription: {description or name}\n---\n\n"
        + (body or f"# {name}\n\n{description}\n")
    )
    (dest / "SKILL.md").write_text(content, encoding="utf-8")
    return {"ok": True, "name": name, "path": str(dest / "SKILL.md")}


def read_skill(name: str, workdir: Path | None = None) -> dict[str, Any]:
    for skill in discover_skills(workdir):
        if skill.name == name or skill.name.lower() == name.lower():
            return {
                "ok": True,
                "name": skill.name,
                "description": skill.description,
                "path": str(skill.path),
                "source": skill.source,
                "enabled": skill.enabled,
                "body": skill.body,
            }
    raise KeyError(name)


def skills_context_block(workdir: Path | None = None, *, explicit: list[str] | None = None) -> str:
    """注入模型上下文：已启用 skill 的名称与简介；explicit 为 $skill 显式调用。"""
    skills = discover_skills(workdir)
    enabled = [s for s in skills if s.enabled]
    if not enabled and not explicit:
        return ""
    lines = ["【可用 Skills】"]
    for s in enabled:
        lines.append(f"- ${s.name}: {s.description}")
    if explicit:
        lines.append("【用户显式调用的 Skills】")
        for name in explicit:
            hit = next((s for s in skills if s.name.lower() == name.lower()), None)
            if hit:
                lines.append(f"### ${hit.name}\n{hit.body[:6000]}")
            else:
                lines.append(f"（未找到 skill：{name}）")
    return "\n".join(lines)


_SKILL_TOKEN_RE = re.compile(r"\$([A-Za-z0-9._-]{1,64})")


def extract_skill_mentions(text: str) -> list[str]:
    return list(dict.fromkeys(_SKILL_TOKEN_RE.findall(text or "")))
