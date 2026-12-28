"""vrcal app: OSC bridge + SteamVR dashboard overlay in one process."""
from __future__ import annotations

import sys
import threading
import time
from typing import Dict, List, Tuple

import openvr

try:  # keep Unicode output working when stdout is redirected
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from .calibrate import solve_symmetry
from .config import load_config, load_settings, save_config
from .i18n import normalize_language, tr
from .osc_bridge import OscBridge
from .overlay import Button, OverlayPanel
from .roles import DEFAULT_VRCHAT_INDEX

INDEX_TO_ROLE = {index: role for role, index in DEFAULT_VRCHAT_INDEX.items()}


class App:
    def __init__(self, listen_port: int = 9100, rate: float = 72.0) -> None:
        self.bridge = OscBridge(listen_port=listen_port, rate=rate)
        self.thread: threading.Thread | None = None
        self.panel: OverlayPanel | None = None
        self.language = normalize_language(load_settings().get("language"))
        self.status = self._t("starting...")
        self.running = False

    def _t(self, text: str, **values) -> str:
        return tr(self.language, text, **values)

    # -- bridge thread ----------------------------------------------------
    def start_bridge(self) -> None:
        def run() -> None:
            try:
                self.bridge.run()
            except Exception as exc:  # noqa: BLE001
                self.status = self._t("bridge failed: {error}", error=exc)

        self.thread = threading.Thread(target=run, daemon=True, name="osc-bridge")
        self.thread.start()

    # -- capture ----------------------------------------------------------
    def capture_tpose(self, seconds: float = 2.0) -> Dict[str, dict]:
        samples: Dict[str, List[Tuple[float, float, float]]] = {}
        rotations: Dict[str, List[Tuple[float, float, float]]] = {}
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            for address, args in list(self.bridge.state.items()):
                parts = address.split("/")
                if len(parts) != 5 or parts[1] != "tracking" or parts[2] != "trackers":
                    continue
                target, kind = parts[3], parts[4]
                if not target.isdigit() or len(args) < 3:
                    continue
                role = INDEX_TO_ROLE.get(int(target))
                if not role:
                    continue
                if kind == "position":
                    samples.setdefault(role, []).append(tuple(args[:3]))
                elif kind == "rotation":
                    rotations.setdefault(role, []).append(tuple(args[:3]))
            time.sleep(0.03)

        captured: Dict[str, dict] = {}
        for role, points in samples.items():
            pos = tuple(sum(p[i] for p in points) / len(points) for i in range(3))
            rots = rotations.get(role) or [(0.0, 0.0, 0.0)]
            rot = tuple(sum(r[i] for r in rots) / len(rots) for i in range(3))
            captured[role] = {"pos": pos, "rot": rot}
        return captured

    def do_calibrate(self) -> None:
        self.status = self._t("capturing T-pose (2 s)...")
        captured = self.capture_tpose(2.0)
        if not captured:
            self.status = self._t("no data from SlimeVR")
            return
        profile = solve_symmetry(captured, name="T-pose")
        cfg = load_config()
        key = cfg.get("active", "default")
        profile["avatar_id"] = cfg["profiles"].get(key, {}).get("avatar_id", "")
        cfg["profiles"][key] = profile
        save_config(cfg)
        self.bridge.config = load_config()
        self.status = self._t(
            "T-pose saved ({count} trackers)", count=len(captured)
        )

    def do_reset(self) -> None:
        cfg = load_config()
        key = cfg.get("active", "default")
        for role, off in cfg["profiles"][key].get("offsets", {}).items():
            off["pos"] = [0.0, 0.0, 0.0]
            off["rot"] = [0.0, 0.0, 0.0]
        save_config(cfg)
        self.bridge.config = load_config()
        self.status = self._t("offsets reset")

    # -- overlay loop -----------------------------------------------------
    def run(self) -> None:
        openvr.init(openvr.VRApplication_Overlay)
        try:
            self.panel = OverlayPanel(key="vrcal.dashboard", name="FBT Relay")
        except Exception as exc:  # noqa: BLE001
            print(f"overlay init failed: {exc}")
            openvr.shutdown()
            return

        self.start_bridge()
        self.running = True
        buttons = [
            Button("tpose", self._t("T-pose (2 s)"), (32, 470, 300, 530)),
            Button("reset", self._t("Reset offsets"), (316, 470, 600, 530)),
            Button("save", self._t("Save"), (616, 470, 868, 530)),
        ]
        print("FBT Relay overlay: open the SteamVR dashboard and look for the FBT Relay tab")
        try:
            while self.running:
                clicked = self.panel.poll_events()
                for key in clicked:
                    if key == "tpose":
                        self.do_calibrate()
                    elif key == "reset":
                        self.do_reset()

                profile = self.bridge.profile()
                offsets = profile.get("offsets", {})
                non_zero = sum(
                    1 for off in offsets.values()
                    if any(abs(v) > 1e-4 for v in off.get("pos", [])) or any(abs(v) > 1e-4 for v in off.get("rot", []))
                )
                roles = len(self.bridge.seen_roles)
                lines = [
                    self._t("Profile: {name}", name=profile.get("name", "?")),
                    self._t("Trackers in stream: {roles}/8", roles=roles),
                    self._t("Non-zero offsets: {non_zero}", non_zero=non_zero),
                    self.status,
                ]
                self.panel.render(
                    lines,
                    buttons,
                    footer=self._t("Press “T-pose” and hold it for 2 seconds"),
                )
                time.sleep(0.1)
        except KeyboardInterrupt:
            pass
        finally:
            self.running = False
            self.panel.destroy()
            openvr.shutdown()
