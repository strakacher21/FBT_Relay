"""Regression check: maximize/restore must reflow, not re-scale, all widgets."""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time

tmp = tempfile.mkdtemp(prefix="fbt-relay-gui-resize-test-")
os.environ["APPDATA"] = os.path.join(tmp, "appdata")
os.environ["VRCAL_CUSTOM_OFFSETS"] = os.path.join(tmp, "custom_offsets.json")
os.environ["VRCAL_PROPORTIONS"] = os.path.join(tmp, "imported-proportions.json")

import fbt_relay.gui as gui  # noqa: E402


def pump(root, seconds: float) -> float:
    """Process Tk events and return the longest single UI stall, in ms."""
    longest = 0.0
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        started = time.perf_counter()
        root.update()
        longest = max(longest, time.perf_counter() - started)
        time.sleep(0.002)
    return longest * 1000.0


def main() -> None:
    if sys.platform != "win32":
        print("gui resize check skipped (Windows only)")
        return

    app = gui.Gui()
    root = app.root
    original_set_widget_scaling = gui.ctk.set_widget_scaling
    try:
        # The first paint is expensive in CustomTkinter; let it finish first.
        pump(root, 1.2)
        scaling_calls: list[float] = []
        gui.ctk.set_widget_scaling = lambda value: scaling_calls.append(value)

        root.state("zoomed")
        zoom_stall = pump(root, 0.8)
        assert root.state() == "zoomed"
        assert scaling_calls == [], "maximize triggered a full widget rescale"
        dpi = root._get_window_scaling()
        margin, top = round(24 * dpi), round(18 * dpi)
        assert app.content.winfo_width() == root.winfo_width() - 2 * margin
        assert app.content.winfo_height() == root.winfo_height() - 2 * top

        root.state("normal")
        restore_stall = pump(root, 0.8)
        assert root.state() == "normal"
        assert scaling_calls == [], "restore triggered a full widget rescale"
        assert app.content.winfo_width() == root.winfo_width() - 2 * margin
        assert app.content.winfo_height() == app.content.winfo_reqheight()
        assert zoom_stall < 1500.0 and restore_stall < 1500.0
        print(
            f"gui resize ok (max UI stall: zoom {zoom_stall:.0f} ms, "
            f"restore {restore_stall:.0f} ms)"
        )
    finally:
        gui.ctk.set_widget_scaling = original_set_widget_scaling
        app._close()
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
