"""Register FBT Relay as a SteamVR startup overlay application.

Run this helper from a source checkout, or run ``FBT_Relay.exe
setup-autostart`` when using the packaged executable.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fbt_relay.steamvr_setup import register_for_current_install  # noqa: E402


def main() -> None:
    register_for_current_install()


if __name__ == "__main__":
    main()
