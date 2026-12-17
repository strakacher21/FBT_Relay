"""SteamVR startup entry point for FBT Relay."""
from __future__ import annotations

import os
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fbt_relay.autostart import main

if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001
        try:
            from fbt_relay.autostart import AUTOSTART_LOG

            with open(AUTOSTART_LOG, "a", encoding="utf-8") as log:
                log.write(traceback.format_exc())
        except Exception:  # noqa: BLE001
            pass
