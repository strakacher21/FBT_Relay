"""Packaged entry point for FBT Relay."""
from __future__ import annotations

import os
import sys
import time
import traceback


def _report_fatal_error() -> None:
    """Leave a crash log and notify an interactive user when startup fails."""
    details = traceback.format_exc()
    try:
        appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
        log_dir = os.path.join(appdata, "vrcal")
        os.makedirs(log_dir, exist_ok=True)
        log_path = os.path.join(log_dir, "crash.log")
        with open(log_path, "a", encoding="utf-8") as log:
            log.write(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} FBT Relay startup error ===\n")
            log.write(details)
        interactive = not sys.argv[1:] or sys.argv[1].lower() in {"gui", "autostart"}
        if interactive:
            import ctypes

            ctypes.windll.user32.MessageBoxW(
                None,
                f"FBT Relay не удалось запустить.\n\n{details[-1600:]}",
                "FBT Relay",
                0x10,
            )
    except Exception:  # noqa: BLE001 - reporting must never hide the original error
        pass


if __name__ == "__main__":
    try:
        from fbt_relay.__main__ import main

        raise SystemExit(main())
    except SystemExit:
        raise
    except BaseException:  # noqa: BLE001 - show a useful error for a GUI launch
        _report_fatal_error()
        raise
