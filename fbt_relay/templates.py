"""Persistent offset templates for FBT Relay."""
from __future__ import annotations

import json
import os
import uuid
from typing import Any, Dict, Iterable, List

from .config import TRACKER_ROLES, data_dir
from .i18n import normalize_language, tr

TEMPLATES_VERSION = 1
DEFAULT_TEMPLATE_COUNT = 3


def blank_offsets() -> Dict[str, Dict[str, list[float]]]:
    return {
        role: {"pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0, 0.0]}
        for role in TRACKER_ROLES
    }


def _vector(value: Any, default: Iterable[float]) -> List[float]:
    fallback = [float(component) for component in default]
    if not isinstance(value, (list, tuple)) or len(value) < 3:
        return fallback
    try:
        return [float(value[0]), float(value[1]), float(value[2])]
    except (TypeError, ValueError):
        return fallback


def copy_offsets(offsets: Any) -> Dict[str, Dict[str, list[float]]]:
    """Return a validated deep copy of per-role offsets."""
    source = offsets if isinstance(offsets, dict) else {}
    result: Dict[str, Dict[str, list[float]]] = {}
    for role in TRACKER_ROLES:
        entry = source.get(role)
        if not isinstance(entry, dict):
            entry = {}
        result[role] = {
            "pos": _vector(entry.get("pos"), (0.0, 0.0, 0.0)),
            "rot": _vector(entry.get("rot"), (0.0, 0.0, 0.0)),
        }
    return result


def new_template(
    name: str,
    offsets: Any = None,
    template_id: str | None = None,
) -> Dict[str, Any]:
    return {
        "id": template_id or uuid.uuid4().hex,
        "name": name.strip(),
        "offsets": copy_offsets(offsets),
    }


def templates_path() -> str:
    return os.path.join(data_dir(), "templates.json")


def default_store(language: str = "en") -> Dict[str, Any]:
    language = normalize_language(language)
    templates = [
        new_template(tr(language, "Preset {n}", n=index))
        for index in range(1, DEFAULT_TEMPLATE_COUNT + 1)
    ]
    return {"version": TEMPLATES_VERSION, "active": None, "templates": templates}


def save_store(store: Dict[str, Any]) -> None:
    os.makedirs(data_dir(), exist_ok=True)
    path = templates_path()
    temporary = path + ".tmp"
    with open(temporary, "w", encoding="utf-8") as fh:
        json.dump(store, fh, indent=2, ensure_ascii=False)
    os.replace(temporary, path)


def _normalize_template(raw: Any, seen_ids: set[str]) -> Dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    name = raw.get("name")
    if not isinstance(name, str) or not name.strip():
        return None
    template_id = raw.get("id")
    if not isinstance(template_id, str) or not template_id.strip() or template_id in seen_ids:
        template_id = uuid.uuid4().hex
    seen_ids.add(template_id)
    return new_template(name, raw.get("offsets"), template_id)


def load_store(language: str = "en") -> Dict[str, Any]:
    path = templates_path()
    if not os.path.isfile(path):
        store = default_store(language)
        try:
            save_store(store)
        except OSError:
            pass
        return store

    try:
        with open(path, encoding="utf-8") as fh:
            raw = json.load(fh)
        if not isinstance(raw, dict) or not isinstance(raw.get("templates"), list):
            raise ValueError("invalid templates store")
        seen_ids: set[str] = set()
        templates = []
        for entry in raw["templates"]:
            template = _normalize_template(entry, seen_ids)
            if template is not None:
                legacy = {
                    "Template 1": "Preset 1",
                    "Template 2": "Preset 2",
                    "Template 3": "Preset 3",
                }
                template["name"] = legacy.get(template["name"], template["name"])
                templates.append(template)
        if raw["templates"] and not templates:
            raise ValueError("no valid templates")
        ids = {template["id"] for template in templates}
        active = raw.get("active")
        if active not in ids:
            active = None
        return {"version": TEMPLATES_VERSION, "active": active, "templates": templates}
    except (OSError, ValueError, TypeError):
        store = default_store(language)
        try:
            save_store(store)
        except OSError:
            pass
        return store
