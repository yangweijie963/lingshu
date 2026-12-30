"""最近工作区项目列表：持久化到 ~/.lingshu/projects.json。"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from lingshu.pairing import STORE_PATH

DEFAULT_PROJECTS_PATH = STORE_PATH.parent / "projects.json"
_MAX_PROJECTS = 30


class ProjectStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path else DEFAULT_PROJECTS_PATH
        self._items: list[dict[str, Any]] = []
        self.load()

    def load(self) -> None:
        self._items = []
        if not self.path.is_file():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        raw = data.get("projects") if isinstance(data, dict) else None
        if not isinstance(raw, list):
            return
        for item in raw:
            if not isinstance(item, dict):
                continue
            path = str(item.get("path") or "").strip()
            if not path:
                continue
            self._items.append(
                {
                    "path": path,
                    "name": str(item.get("name") or Path(path).name or path),
                    "last_opened": float(item.get("last_opened") or 0),
                }
            )

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"projects": self._items[:_MAX_PROJECTS]}
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def list(self, *, current: Path | None = None) -> list[dict[str, Any]]:
        current_resolved = Path(current).expanduser().resolve() if current is not None else None
        # 确保当前目录出现在列表中（不写盘、不递归）
        if current_resolved is not None and current_resolved.is_dir():
            key = str(current_resolved)
            if not any(
                Path(item["path"]).expanduser().resolve() == current_resolved for item in self._items
            ):
                self._items.insert(
                    0,
                    {
                        "path": key,
                        "name": current_resolved.name or key,
                        "last_opened": time.time(),
                    },
                )
        items = sorted(self._items, key=lambda x: x.get("last_opened") or 0, reverse=True)
        out: list[dict[str, Any]] = []
        for item in items[:_MAX_PROJECTS]:
            path = Path(item["path"])
            try:
                resolved = path.expanduser().resolve()
                exists = resolved.is_dir()
            except OSError:
                resolved = path
                exists = False
            out.append(
                {
                    "path": item["path"],
                    "name": item.get("name") or path.name or item["path"],
                    "last_opened": item.get("last_opened") or 0,
                    "exists": exists,
                    "current": bool(current_resolved and resolved == current_resolved),
                }
            )
        return out

    def most_recent_existing(self) -> Path | None:
        """返回最近打开且仍存在的项目目录。"""
        items = sorted(self._items, key=lambda x: float(x.get("last_opened") or 0), reverse=True)
        for item in items:
            try:
                path = Path(str(item.get("path") or "")).expanduser().resolve()
            except OSError:
                continue
            if path.is_dir():
                return path
        return None

    def touch(self, workdir: str, *, persist: bool = True) -> list[dict[str, Any]]:
        path = Path(workdir).expanduser().resolve()
        if not path.is_dir():
            raise ValueError(f"工作目录不存在：{path}")
        key = str(path)
        name = path.name or key
        now = time.time()
        found = None
        for item in self._items:
            if Path(item["path"]).expanduser().resolve() == path:
                found = item
                break
        if found is None:
            self._items.insert(0, {"path": key, "name": name, "last_opened": now})
        else:
            found["path"] = key
            found["name"] = name
            found["last_opened"] = now
        # 去重并截断
        seen: set[str] = set()
        uniq: list[dict[str, Any]] = []
        for item in sorted(self._items, key=lambda x: x.get("last_opened") or 0, reverse=True):
            p = str(Path(item["path"]).expanduser().resolve())
            if p in seen:
                continue
            seen.add(p)
            item["path"] = p
            uniq.append(item)
        self._items = uniq[:_MAX_PROJECTS]
        if persist:
            self.save()
        return self.list(current=path)
