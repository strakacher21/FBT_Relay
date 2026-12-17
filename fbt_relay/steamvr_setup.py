"""Register FBT Relay as a SteamVR startup overlay application."""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path
from typing import Dict

APP_KEY = "fbtrelay.overlay"
DATA_DIR = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "vrcal"
MANIFEST_PATH = DATA_DIR / "fbtrelay.vrmanifest"


def _steam_config_dir() -> Path:
    candidates = []
    program_files = os.environ.get("ProgramFiles(x86)") or os.environ.get("ProgramFiles")
    if program_files:
        candidates.append(Path(program_files) / "Steam" / "config")
    candidates.append(Path(r"C:\Program Files (x86)\Steam\config"))
    for candidate in candidates:
        if (candidate / "appconfig.json").is_file():
            return candidate
    raise FileNotFoundError("Steam config directory with appconfig.json was not found")


def _launch_spec() -> tuple[Path, str, Path]:
    """Return (executable, arguments, working directory) for the manifest.

    A packaged FBT_Relay.exe registers itself.  When the setup helper is run
    from a source checkout, prefer a built executable in the checkout; fall
    back to the original pythonw/autostart-script setup otherwise.
    """
    if getattr(sys, "frozen", False):
        executable = Path(sys.executable).resolve()
        return executable, "autostart", executable.parent

    root = Path(__file__).resolve().parent.parent
    packaged = root / "FBT_Relay.exe"
    if packaged.is_file():
        return packaged.resolve(), "autostart", root

    pythonw = Path(sys.executable).with_name("pythonw.exe")
    autostart_script = root / "fbtrelay_autostart.pyw"
    if not pythonw.is_file():
        raise FileNotFoundError(f"pythonw.exe not found next to {sys.executable}")
    if not autostart_script.is_file():
        raise FileNotFoundError(f"autostart script not found: {autostart_script}")
    return pythonw, f'"{autostart_script}"', root


def register_for_current_install() -> Dict[str, str]:
    binary, arguments, working_directory = _launch_spec()
    if not binary.is_file():
        raise FileNotFoundError(f"FBT Relay executable not found: {binary}")

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    manifest = {
        "source": "builtin",
        "applications": [
            {
                "app_key": APP_KEY,
                "launch_type": "binary",
                "binary_path_windows": str(binary),
                "arguments": arguments,
                "working_directory": str(working_directory),
                "is_dashboard_overlay": True,
                "strings": {
                    "en_us": {
                        "name": "FBT Relay",
                        "description": "Starts the FBT Relay tracker bridge and settings window with SteamVR.",
                    }
                },
            }
        ],
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    steam_config = _steam_config_dir()
    appconfig_path = steam_config / "appconfig.json"
    backup = appconfig_path.with_name(
        appconfig_path.name + ".bak-fbtrelay-" + time.strftime("%Y%m%d-%H%M%S")
    )
    shutil.copy2(appconfig_path, backup)
    data = json.loads(appconfig_path.read_text(encoding="utf-8"))
    paths = data.setdefault("manifest_paths", [])
    manifest_text = str(MANIFEST_PATH)
    if manifest_text not in paths:
        paths.append(manifest_text)
    appconfig_path.write_text(json.dumps(data, indent=3) + "\n", encoding="utf-8")

    vrappconfig_dir = steam_config / "vrappconfig"
    vrappconfig_dir.mkdir(parents=True, exist_ok=True)
    vrappconfig = vrappconfig_dir / f"{APP_KEY}.vrappconfig"
    vrappconfig.write_text(
        json.dumps({"autolaunch": True, "last_launch_time": "0"}, indent=3) + "\n",
        encoding="utf-8",
    )
    result = {
        "binary": str(binary),
        "arguments": arguments,
        "manifest": str(MANIFEST_PATH),
        "appconfig": str(appconfig_path),
        "backup": str(backup),
        "vrappconfig": str(vrappconfig),
    }
    for label, value in result.items():
        print(f"{label}: {value}")
    return result
