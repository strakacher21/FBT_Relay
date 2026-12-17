"""Register FBT Relay as a SteamVR startup overlay application."""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path

APP_KEY = "fbtrelay.overlay"
ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "vrcal"
MANIFEST_PATH = DATA_DIR / "fbtrelay.vrmanifest"
AUTOSTART_SCRIPT = ROOT / "fbtrelay_autostart.pyw"
PYTHONW = Path(sys.executable).with_name("pythonw.exe")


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


def main() -> None:
    if not PYTHONW.is_file():
        raise FileNotFoundError(f"pythonw.exe not found next to {sys.executable}")
    if not AUTOSTART_SCRIPT.is_file():
        raise FileNotFoundError(f"autostart script not found: {AUTOSTART_SCRIPT}")

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    manifest = {
        "source": "builtin",
        "applications": [
            {
                "app_key": APP_KEY,
                "launch_type": "binary",
                "binary_path_windows": str(PYTHONW),
                "arguments": f'"{AUTOSTART_SCRIPT}"',
                "working_directory": str(ROOT),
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
    print("manifest:", MANIFEST_PATH)
    print("appconfig:", appconfig_path)
    print("backup:", backup)
    print("vrappconfig:", vrappconfig)


if __name__ == "__main__":
    main()
