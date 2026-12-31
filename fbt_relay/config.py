"""Profile storage: per-avatar tracker offsets.

Layout of %APPDATA%\\vrcal\\profiles.json:
{
  "version": 1,
  "active": "default",
  "profiles": {
    "default": {
      "name": "Default",
      "avatar_id": "",                  # VRChat avatar id (avtr_...) or "" = fallback
      "send_rotation": true,
      "vrchat_index": {"WAIST": 1, ...},
      "offsets": {
        "LEFT_FOOT": {"pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0, 0.0]},
        ...
      }
    }
  }
}
"""
from __future__ import annotations

import json
import os
from typing import Any, Dict

from .i18n import normalize_language
from .roles import DEFAULT_VRCHAT_INDEX, ROLES

DEFAULT_OFFSET = {"pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0, 0.0]}
TRACKER_ROLES = [
    "WAIST",
    "CHEST",
    "LEFT_FOOT",
    "RIGHT_FOOT",
    "LEFT_KNEE",
    "RIGHT_KNEE",
    "LEFT_ELBOW",
    "RIGHT_ELBOW",
]


def data_dir() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    path = os.path.join(base, "vrcal")
    os.makedirs(path, exist_ok=True)
    return path


def config_path() -> str:
    return os.path.join(data_dir(), "profiles.json")


def new_profile(name: str = "Default", avatar_id: str = "") -> Dict[str, Any]:
    return {
        "name": name,
        "avatar_id": avatar_id,
        "send_rotation": True,
        "vrchat_index": dict(DEFAULT_VRCHAT_INDEX),
        "offsets": {role: {"pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0, 0.0]} for role in ROLES if role != "HMD"},
    }


def load_config() -> Dict[str, Any]:
    path = config_path()
    if not os.path.exists(path):
        cfg = {"version": 1, "active": "default", "profiles": {"default": new_profile()}}
        save_config(cfg)
        return cfg
    with open(path, "r", encoding="utf-8") as fh:
        cfg = json.load(fh)
    cfg.setdefault("profiles", {})
    cfg.setdefault("active", "default")
    if cfg["active"] not in cfg["profiles"]:
        cfg["profiles"]["default"] = new_profile()
        cfg["active"] = "default"
    # fill missing roles/keys for forward compatibility
    for profile in cfg["profiles"].values():
        profile.setdefault("vrchat_index", dict(DEFAULT_VRCHAT_INDEX))
        profile.setdefault("send_rotation", True)
        offsets = profile.setdefault("offsets", {})
        for role in ROLES:
            if role == "HMD":
                continue
            offsets.setdefault(role, {"pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0, 0.0]})
    return cfg


def save_config(cfg: Dict[str, Any]) -> None:
    path = config_path()
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def settings_path() -> str:
    return os.path.join(data_dir(), "settings.json")


def load_settings() -> Dict[str, Any]:
    """Per-user settings that are not avatar/profile specific."""
    data: Dict[str, Any] = {
        "roles": list(TRACKER_ROLES),
        "language": "en",
        "autostart": True,
        "minimize_to_tray": True,
    }
    path = settings_path()
    if not os.path.exists(path):
        return data
    try:
        with open(path, encoding="utf-8") as fh:
            raw = json.load(fh)
        roles = raw.get("roles")
        if isinstance(roles, list):
            data["roles"] = [role for role in TRACKER_ROLES if role in roles]
        data["language"] = normalize_language(raw.get("language"))
        autostart = raw.get("autostart")
        if isinstance(autostart, bool):
            data["autostart"] = autostart
        minimize_to_tray = raw.get("minimize_to_tray")
        if isinstance(minimize_to_tray, bool):
            data["minimize_to_tray"] = minimize_to_tray
    except Exception:  # noqa: BLE001 - fall back to defaults
        pass
    return data


def save_settings(settings: Dict[str, Any]) -> None:
    os.makedirs(data_dir(), exist_ok=True)
    tmp = settings_path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(settings, fh, indent=2, ensure_ascii=False)
    os.replace(tmp, settings_path())
