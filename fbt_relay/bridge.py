"""The bridge: SteamVR trackers -> VRChat OSC trackers (with calibration offsets)."""
from __future__ import annotations

import glob
import json
import math
import os
import threading
import time
from typing import Dict, Optional

import openvr

from .config import TRACKER_ROLES, data_dir, load_config, load_settings
from .openvr_source import OpenVrSource
from .osc import OscListener, OscSender, encode_message
from .roles import DEFAULT_VRCHAT_INDEX
from .slimevr_model import build_reference as build_slimevr_reference
from .slimevr_model import load_proportions

VRC_LOG_DIR = os.path.join(os.environ.get("USERPROFILE", ""), "AppData", "LocalLow", "VRChat", "VRChat")
CALIBRATION_MARKERS = ("Calibrating trackers...", "Calibrate FBT and reload avatar")
CALIBRATION_SECONDS = 6.0
DEFAULT_DRIVER_RATE = 240.0
MAX_DRIVER_RATE = 480.0


class Bridge:
    def __init__(
        self,
        rate: float = DEFAULT_DRIVER_RATE,
        host: str = "127.0.0.1",
        sink: str = "osc",
        takeover: bool = False,
    ) -> None:
        self.rate = max(10.0, min(MAX_DRIVER_RATE, rate))
        self.host = host
        self.sink = sink
        # Takeover mode: live offsets are applied inside the forked SlimeVR
        # OpenVR driver.  This bridge only keeps the old proxy driver idle and
        # feeds it the synthetic T-pose during VRChat calibration.
        self.takeover = bool(takeover) and sink == "driver"
        # Driver poses are interpreted in raw tracking space; SteamVR applies the
        # standing/seated zero pose (and OVRAS Space Drag) exactly once.  Reading
        # the source in Standing space and forwarding it to the driver would apply
        # the playspace offset twice and double-move our proxies.
        self.universe = (
            openvr.TrackingUniverseRawAndUncalibrated
            if sink == "driver"
            else openvr.TrackingUniverseStanding
        )
        self.source = OpenVrSource(universe=self.universe)
        self.sender = OscSender(host, 9000)
        self.listener = OscListener(host, 9001)
        self.pipe = None
        if sink == "driver":
            from .pipe_server import PipeServer

            self.pipe = PipeServer()
        self.config = load_config()
        self.avatar_id = ""
        self.running = False
        self.sent_frames = 0
        self.last_status = 0.0
        self._status_write = 0.0
        self._seen_roles: set[str] = set()
        self.last_devices: Dict[str, object] = {}
        self._next_pipe_try = 0.0
        self.calibration_until = 0.0
        self.use_synthetic_tpose = os.environ.get("VRCAL_CALIB_TPOSE", "1") == "1"
        self.tpose_mode = os.environ.get("VRCAL_TPOSE_MODE", "canonical")
        self.default_proportions_path = os.path.join(
            os.path.dirname(__file__), "default_body_proportions.json"
        )
        self._proportions = None
        self.avatar_fbx = os.environ.get("VRCAL_AVATAR_FBX", "")
        self._fbx_bones = None
        self.standable_model_path = os.environ.get(
            "VRCAL_STANDABLE_MODEL", os.path.join(os.path.dirname(__file__), "standable_model.json")
        )
        self._standable_model = None
        self.force_tpose = os.environ.get("VRCAL_FORCE_TPOSE", "0") == "1"
        self._player_height: Optional[float] = None
        self.avatar_eye_height: Optional[float] = None
        self.tracking_scale: Optional[float] = None
        self.align_pos: Optional[tuple] = None
        self.align_yaw: Optional[float] = None
        self.auto_confirm = os.environ.get("VRCAL_AUTO_CONFIRM", "1") == "1"
        self.sweep = os.environ.get("VRCAL_SWEEP", "0") == "1"
        self._calib_start = 0.0
        self._watch_stop = False
        self.probe_plan_path = os.environ.get(
            "VRCAL_TPOSE_PROBE", os.path.join(os.path.dirname(__file__), "probe_plan.json")
        )
        self.probe_log_path = os.environ.get(
            "VRCAL_PROBE_LOG",
            os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "captures", "probe_results.jsonl"),
        )
        self._probe_plan = None
        self._probe_mtime = 0.0
        self._probe_index = -1
        self._probe_current = None
        bundled_body_offsets = os.path.join(os.path.dirname(__file__), "body_offsets.json")
        user_body_offsets = os.path.join(data_dir(), "body_offsets.json")
        self.body_offsets_path = os.environ.get(
            "VRCAL_BODY_OFFSETS",
            bundled_body_offsets
            if os.path.isfile(bundled_body_offsets)
            else user_body_offsets,
        )
        self._body_offsets = None
        self._world_offsets = None
        self._body_basis = None
        self._fallback_basis = None
        self._abs_targets = None
        self._live_offsets = None
        self._abs_offsets_hmd = None
        self._reference_source = "none"
        self._abs_rotations = None
        self.custom_offsets_path = os.environ.get(
            "VRCAL_CUSTOM_OFFSETS", os.path.join(data_dir(), "custom_offsets.json")
        )
        self._custom_offsets = {}
        self._custom_mtime = 0.0
        self._custom_check = 0.0
        self.bridge_status_path = os.path.join(data_dir(), "bridge_status.json")
        self._last_targets = None
        self._settings = load_settings()
        self._enabled_roles = [r for r in TRACKER_ROLES if r in (self._settings.get("roles") or [])]
        self._canonical_roles = set()
        self._roles_check = 0.0
        self._load_model_reference()

    # -- driver sink ------------------------------------------------------
    def send_to_driver(self, devices: Dict[str, object], profile: dict) -> None:
        from .pipe_server import pack_frame
        from .pose_math import pose_to_matrix
        from .roles import DEFAULT_VRCHAT_INDEX

        index = profile.get("vrchat_index") or DEFAULT_VRCHAT_INDEX
        offsets = profile.get("offsets", {})
        canon = self._canonical_live_offsets(devices) if self.tpose_mode == "canonical" else None
        custom = self._load_custom_offsets()
        custom_enabled = bool(custom.get("enabled", True)) if custom else True
        custom_offsets = (custom.get("offsets") or {}) if (custom and custom_enabled) else {}
        right, up, forward = self._body_yaw_basis(devices)
        src_offsets = canon
        if self.tpose_mode == "absolute":
            src_offsets = self._live_offsets
        elif self.tpose_mode != "canonical":
            src_offsets = self._world_offsets
        views = []
        reference_ready = bool(self._abs_offsets_hmd and self._abs_rotations)
        for role, vr_index in index.items():
            if self.tpose_mode == "canonical":
                if not reference_ready:
                    views.append((vr_index - 1, False, [0.0] * 12))
                    continue
                if role not in self._canonical_roles:
                    views.append((vr_index - 1, False, [0.0] * 12))
                    continue
            device = devices.get(role)
            if device is None:
                views.append((vr_index - 1, False, [0.0] * 12))
                continue
            role_enabled = role in self._enabled_roles and custom_enabled
            off = offsets.get(role, {}) if role_enabled else {}
            pos_off = off.get("pos", [0.0, 0.0, 0.0])
            rot_off = off.get("rot", [0.0, 0.0, 0.0])
            woff = (
                ((src_offsets or {}).get(role) or [0.0, 0.0, 0.0])
                if role_enabled
                else [0.0, 0.0, 0.0]
            )
            coff = (custom_offsets.get(role) or {}) if role_enabled else {}
            cpos = coff.get("pos") or [0.0, 0.0, 0.0]
            crot = coff.get("rot") or [0.0, 0.0, 0.0]
            cworld = [
                right[i] * float(cpos[0]) + up[i] * float(cpos[1]) + forward[i] * float(cpos[2]) for i in range(3)
            ]
            if getattr(device, "matrix", None):
                m = list(device.matrix)
            else:
                m = list(pose_to_matrix(device.position, device.rotation_euler, ovr=False))
            base_pos = [m[3], m[7], m[11]]
            r_base = [[m[0], m[1], m[2]], [m[4], m[5], m[6]], [m[8], m[9], m[10]]]
            new_pos = [base_pos[i] + float(pos_off[i]) + woff[i] + cworld[i] for i in range(3)]
            rx = float(rot_off[0]) + float(crot[0])
            ry = float(rot_off[1]) + float(crot[1])
            rz = float(rot_off[2]) + float(crot[2])
            if max(abs(rx), abs(ry), abs(rz)) > 1e-9:
                r_delta = self._mat3_mul(
                    self._mat3_mul(self._rot_axis_angle(up, ry), self._rot_axis_angle(right, rx)),
                    self._rot_axis_angle(forward, rz),
                )
                r_new = self._mat3_mul(r_delta, r_base)
            else:
                r_new = r_base
            views.append(
                (
                    vr_index - 1,
                    True,
                    [
                        r_new[0][0], r_new[0][1], r_new[0][2], new_pos[0],
                        r_new[1][0], r_new[1][1], r_new[1][2], new_pos[1],
                        r_new[2][0], r_new[2][1], r_new[2][2], new_pos[2],
                    ],
                )
            )

        if self.pipe is not None and self.pipe.connected:
            if self.pipe.write(pack_frame(views)):
                self.sent_frames += 1
            else:
                self.pipe.reconnect()

    # -- calibration assist ----------------------------------------------
    def watch_vrchat_log(self) -> None:
        """Detect VRChat calibration in its log and trigger the synthetic T-pose."""
        path = ""
        pos = 0
        while not self._watch_stop:
            files = glob.glob(os.path.join(VRC_LOG_DIR, "output_log_*.txt"))
            if not files:
                time.sleep(1.0)
                continue
            newest = max(files, key=os.path.getmtime)
            if newest != path:
                path = newest
                try:
                    pos = os.path.getsize(path)
                except OSError:
                    pos = 0
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as fh:
                    fh.seek(pos)
                    data = fh.read()
                    pos = fh.tell()
            except OSError:
                time.sleep(0.5)
                continue
            import re

            now_t = time.monotonic()
            eye = re.findall(r"eye height:([0-9.]+)", data)
            scale = re.findall(r"tracking scale:([0-9.]+)", data)
            if eye:
                self.avatar_eye_height = float(eye[-1])
            if scale:
                self.tracking_scale = float(scale[-1])
            align = re.findall(
                r"Calibration alignment\.\.\. Position:\(([-\d.]+), ([-\d.]+), ([-\d.]+)\) yaw:([-\d.]+)", data
            )
            if align:
                x, y, z, yaw = align[-1]
                self.align_pos = (float(x), float(y), float(z))
                self.align_yaw = float(yaw)

            if "Restore tracking" in data and now_t < self.calibration_until:
                print("[calib] VRChat finished calibration (Restore tracking)")
                if not self.auto_confirm:
                    print("[calib] VRChat finished calibration by itself")
                self.calibration_until = 0.0

            enter = any(
                k in data
                for k in ("Calibrate FBT and reload avatar", "Preparing for calibration", "Displaying calibration visualizer")
            )
            if enter and now_t >= self.calibration_until:
                self.calibration_until = now_t + 300.0
                self._calib_start = now_t
                self._tpose_logged = False
                if self.tpose_mode in ("probe", "abs_probe"):
                    self._advance_probe_test()
                if self.tpose_mode == "calibrated":
                    self._world_offsets = None
                if self.tpose_mode == "absolute":
                    self._live_offsets = None
                    self._world_offsets = None
                if self.tpose_mode == "canonical":
                    self._world_offsets = None
                    missing = [
                        r
                        for r in TRACKER_ROLES
                        if not (self._abs_offsets_hmd and r in self._abs_offsets_hmd and self._abs_rotations and r in self._abs_rotations)
                    ]
                    if missing:
                        print(
                            "[calib] WARNING: the proportions reference has no data for: "
                            + ", ".join(missing)
                            + "; those roles stay hidden."
                        )
                print(
                    f"[calib] calibration mode -> freezing T-pose "
                    f"(eye={self.avatar_eye_height}, scale={self.tracking_scale})"
                )
                if self.auto_confirm:
                    threading.Thread(target=self._confirm_calibration, daemon=True).start()
            time.sleep(0.2)

    def _confirm_calibration(self) -> None:
        """After the synthetic T-pose is in place, confirm calibration like the triggers do."""
        time.sleep(1.5)
        try:
            # Standable does the same via OSC: one trigger press with One Handed Calibration.
            self.sender.send(encode_message("/input/UseLeft", 1))
            time.sleep(0.4)
            self.sender.send(encode_message("/input/UseLeft", 0))
            print("[calib] sent confirm input (UseLeft)")
        except Exception as exc:  # noqa: BLE001
            print(f"[calib] confirm failed: {exc}")

    def player_height(self) -> float:
        """VRChat stores the user height in the registry; fall back to 1.7 m."""
        if self._player_height is not None:
            return self._player_height
        height = 1.7
        try:
            import winreg

            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\VRChat\VRChat")
            index = 0
            while True:
                try:
                    name, value, _ = winreg.EnumValue(key, index)
                except OSError:
                    break
                index += 1
                if isinstance(name, str) and name.startswith("PlayerHeight"):
                    if isinstance(value, (int, float)) and 1.0 < float(value) < 2.3:
                        height = float(value)
                    break
            winreg.CloseKey(key)
        except Exception:
            pass
        self._player_height = height
        return height

    def _load_body_offsets(self) -> dict:
        if self._body_offsets is None:
            try:
                import json as _json

                with open(self.body_offsets_path, encoding="utf-8") as fh:
                    self._body_offsets = _json.load(fh)
                print(f"[calib] body offsets loaded from {self.body_offsets_path}")
            except Exception as exc:  # noqa: BLE001
                print(f"[calib] cannot load body offsets ({exc})")
                self._body_offsets = {}
        return self._body_offsets

    def _load_model_reference(self) -> bool:
        """Build the calibration reference from the bundled body proportions.

        The reference is the virtual-tracker T-pose SlimeVR would compute for
        this body, not a snapshot of live tracking.  Optional per-role offsets
        are added to both the reference and live poses, so they only bias
        VRChat's device selection and cancel out of the body mapping.

        FBT Relay deliberately always uses the bundled proportions; importing
        the user's SlimeVR proportions was removed.
        """
        source_path = self.default_proportions_path
        proportions = load_proportions(source_path)
        if proportions is None:
            print(
                f"[calib] no usable built-in body proportions: expected {self.default_proportions_path}"
            )
            return False
        try:
            offsets, rotations, roles = build_slimevr_reference(
                proportions, self._load_body_offsets()
            )
        except Exception as exc:  # noqa: BLE001
            print(f"[calib] cannot build reference from body proportions ({exc})")
            return False
        if not offsets or not rotations:
            return False
        self._abs_offsets_hmd = offsets
        self._abs_rotations = rotations
        self._canonical_roles = roles
        self._reference_source = "builtin_body_proportions"
        print(
            f"[calib] reference built from built-in body proportions: "
            f"{source_path} ({len(roles)} roles)"
        )
        return True

    @staticmethod
    def _yaw_basis(hm):
        """Horizontal basis from body yaw, stable while lying down."""
        r00, r02, r20, r22 = hm[0], hm[2], hm[8], hm[10]
        sin_yaw = r02 - r20
        cos_yaw = r00 + r22
        n = math.hypot(sin_yaw, cos_yaw)
        if n < 1e-6:
            return (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, -1.0)
        sin_yaw /= n
        cos_yaw /= n
        return (
            (cos_yaw, 0.0, -sin_yaw),
            (0.0, 1.0, 0.0),
            (-sin_yaw, 0.0, -cos_yaw),
        )

    def _body_yaw_basis(self, devices) -> tuple:
        """Basis for body-relative offsets; never follow the live HMD yaw."""
        for role in ("WAIST", "CHEST"):
            device = devices.get(role)
            if device is not None and getattr(device, "matrix", None):
                self._body_basis = self._yaw_basis(device.matrix)
                return self._body_basis
        if self._body_basis is not None:
            return self._body_basis
        hmd = devices.get("HMD")
        if hmd is not None and getattr(hmd, "matrix", None):
            if self._fallback_basis is None:
                self._fallback_basis = self._yaw_basis(hmd.matrix)
            return self._fallback_basis
        if self._fallback_basis is not None:
            return self._fallback_basis
        return (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, -1.0)

    @staticmethod
    def _mat3_mul(a, b):
        return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]

    @staticmethod
    def _rot_axis_angle(axis, deg: float):
        x, y, z = axis
        n = math.sqrt(x * x + y * y + z * z) or 1.0
        x, y, z = x / n, y / n, z / n
        a = math.radians(float(deg))
        c, s = math.cos(a), math.sin(a)
        C = 1.0 - c
        return [
            [c + x * x * C, x * y * C - z * s, x * z * C + y * s],
            [y * x * C + z * s, c + y * y * C, y * z * C - x * s],
            [z * x * C - y * s, z * y * C + x * s, c + z * z * C],
        ]

    def _reload_settings_roles(self) -> None:
        try:
            roles = load_settings().get("roles") or []
        except Exception:  # noqa: BLE001
            return
        roles = [role for role in TRACKER_ROLES if role in roles]
        if roles != list(self._enabled_roles):
            self._enabled_roles = roles
            self._world_offsets = None
            print(f"[roles] enabled: {', '.join(roles) or 'none'}")

    def _load_custom_offsets(self) -> dict:
        try:
            mtime = os.path.getmtime(self.custom_offsets_path)
        except OSError:
            self._custom_offsets = {}
            self._custom_mtime = 0.0
            return {}
        if mtime != self._custom_mtime:
            try:
                with open(self.custom_offsets_path, encoding="utf-8") as fh:
                    self._custom_offsets = json.load(fh)
                self._custom_mtime = mtime
                data = self._custom_offsets or {}
                roles = len((data.get("offsets") or {}))
                print(f"[custom] offsets loaded ({roles} roles, enabled={data.get('enabled', True)})")
            except Exception as exc:  # noqa: BLE001
                print(f"[custom] cannot load offsets: {exc}")
        return self._custom_offsets

    def _write_bridge_status(self, profile: dict, devices: Dict[str, object]) -> None:
        connected = sorted(k for k in devices if k != "HMD")
        self._seen_roles.update(connected)
        payload = {
            "time": time.time(),
            "mode": self.tpose_mode,
            "trackers": connected,
            "seen_roles": sorted(self._seen_roles),
            "enabled_roles": list(self._enabled_roles),
            "canonical_roles": sorted(self._canonical_roles),
            "reference": self._reference_source,
        }
        try:
            temporary = self.bridge_status_path + ".tmp"
            with open(temporary, "w", encoding="utf-8") as fh:
                json.dump(payload, fh)
            os.replace(temporary, self.bridge_status_path)
        except OSError:
            pass

    def _compute_world_offsets(self) -> None:
        devices = self.last_devices or {}
        offs = self._load_body_offsets()
        self._world_offsets = {}
        right, up, forward = self._body_yaw_basis(devices)
        for role in self._enabled_roles:
            o = offs.get(role) or [0.0, 0.0, 0.0]
            self._world_offsets[role] = [
                right[i] * float(o[0]) + up[i] * float(o[1]) + forward[i] * float(o[2]) for i in range(3)
            ]
        print(
            "[calib] world offsets: "
            + ", ".join(f"{k}=({v[0]:.3f},{v[1]:.3f},{v[2]:.3f})" for k, v in self._world_offsets.items())
        )

    def _canonical_live_offsets(self, devices: Dict[str, object]) -> Dict[str, list]:
        body = self._load_body_offsets()
        right, up, forward = self._body_yaw_basis(devices)
        out = {}
        for role in self._enabled_roles:
            o = body.get(role) or [0.0, 0.0, 0.0]
            out[role] = [
                right[i] * float(o[0]) + up[i] * float(o[1]) + forward[i] * float(o[2]) for i in range(3)
            ]
        return out

    def _advance_probe_test(self) -> None:
        import json as _json

        try:
            mtime = os.path.getmtime(self.probe_plan_path)
        except OSError:
            mtime = 0.0
        if mtime and (self._probe_plan is None or mtime != self._probe_mtime):
            try:
                with open(self.probe_plan_path, encoding="utf-8") as fh:
                    self._probe_plan = _json.load(fh)
                self._probe_mtime = mtime
                self._probe_index = -1
            except Exception as exc:  # noqa: BLE001
                print(f"[probe] cannot load plan: {exc}")
        tests = (self._probe_plan or {}).get("tests") or []
        if not tests:
            self._probe_current = None
            return
        self._probe_index += 1
        test = tests[self._probe_index % len(tests)]
        self._probe_current = test
        line = {"time": time.strftime("%H:%M:%S"), "index": self._probe_index, "name": test.get("name", "")}
        print(f"[probe] test {line['index']} {line['name']}")
        try:
            os.makedirs(os.path.dirname(self.probe_log_path), exist_ok=True)
            with open(self.probe_log_path, "a", encoding="utf-8") as fh:
                fh.write(_json.dumps(line) + "\n")
        except OSError:
            pass

    def _send_calibration_tpose(self, index: dict) -> bool:
        from .pipe_server import pack_frame
        from .pose_math import pose_to_matrix
        from .tpose import build_tpose_from_devices, build_tpose_world

        devices = self.last_devices or {}
        tpose = None
        if self.tpose_mode == "canonical":
            if not (self._abs_offsets_hmd and self._abs_rotations):
                return False
            hmd = devices.get("HMD")
            if hmd is None or not getattr(hmd, "matrix", None):
                return False
            hm = hmd.matrix
            right, up, forward = self._yaw_basis(hm)
            hmd_pos = (hm[3], hm[7], hm[11])
            targets = {}
            for role, o in self._abs_offsets_hmd.items():
                if role not in self._canonical_roles or role not in devices:
                    continue
                targets[role] = [
                    hmd_pos[i] + right[i] * float(o[0]) + up[i] * float(o[1]) + forward[i] * float(o[2])
                    for i in range(3)
                ]
            self._last_targets = targets
            built = {}
            r_hmd = [[right[0], up[0], -forward[0]], [right[1], up[1], -forward[1]], [right[2], up[2], -forward[2]]]
            for role, target in targets.items():
                rel = (self._abs_rotations or {}).get(role)
                if rel is None:
                    continue
                r_rel = [[rel[0], rel[1], rel[2]], [rel[3], rel[4], rel[5]], [rel[6], rel[7], rel[8]]]
                r_t = [[sum(r_hmd[i][k] * r_rel[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
                m = [
                    r_t[0][0], r_t[0][1], r_t[0][2], target[0],
                    r_t[1][0], r_t[1][1], r_t[1][2], target[1],
                    r_t[2][0], r_t[2][1], r_t[2][2], target[2],
                ]
                built[role] = {"pos": list(target), "rot": [0.0, 0.0, 0.0], "matrix": m}
            tpose = built or None
            if not tpose:
                return False
        if self.tpose_mode == "abs_probe":
            hmd = (self.last_devices or {}).get("HMD")
            if hmd is None or not getattr(hmd, "matrix", None):
                return False
            hm = hmd.matrix
            right, up, forward = self._yaw_basis(hm)
            hmd_pos = (hm[3], hm[7], hm[11])
            offs = (self._probe_current or {}).get("offsets") or {}
            targets = {}
            for role, o in (self._abs_offsets_hmd or {}).items():
                extra = offs.get(role, [0.0, 0.0, 0.0])
                tot = [float(o[i]) + float(extra[i]) for i in range(3)]
                targets[role] = [
                    hmd_pos[i] + right[i] * tot[0] + up[i] * tot[1] + forward[i] * tot[2] for i in range(3)
                ]
            self._last_targets = targets
            if targets:
                live = {}
                for role, target in targets.items():
                    dev = (self.last_devices or {}).get(role)
                    if dev is None:
                        continue
                    live[role] = [target[i] - dev.position[i] for i in range(3)]
                self._live_offsets = live
            built = {}
            for role, target in targets.items():
                dev = devices.get(role)
                if dev is None or not getattr(dev, "matrix", None):
                    continue
                m = list(dev.matrix)
                m[3] = target[0]
                m[7] = target[1]
                m[11] = target[2]
                built[role] = {"pos": list(target), "rot": [0.0, 0.0, 0.0], "matrix": m}
            tpose = built or None
        if self.tpose_mode == "absolute":
            hmd = (self.last_devices or {}).get("HMD")
            if hmd is None or not getattr(hmd, "matrix", None):
                return False
            hm = hmd.matrix
            right, up, forward = self._yaw_basis(hm)
            hmd_pos = (hm[3], hm[7], hm[11])
            targets = {}
            if self._abs_offsets_hmd:
                for role, o in self._abs_offsets_hmd.items():
                    targets[role] = [
                        hmd_pos[i] + right[i] * float(o[0]) + up[i] * float(o[1]) + forward[i] * float(o[2])
                        for i in range(3)
                    ]
            else:
                if self._world_offsets is None:
                    self._compute_world_offsets()
                for role, woff in (self._world_offsets or {}).items():
                    dev = devices.get(role)
                    if dev is None:
                        continue
                    targets[role] = [dev.position[i] + woff[i] for i in range(3)]
            self._last_targets = targets
            if targets:
                live = {}
                for role, target in targets.items():
                    dev = (self.last_devices or {}).get(role)
                    if dev is None:
                        continue
                    live[role] = [target[i] - dev.position[i] for i in range(3)]
                self._live_offsets = live
            built = {}
            for role, target in targets.items():
                dev = devices.get(role)
                if dev is None or not getattr(dev, "matrix", None):
                    continue
                m = list(dev.matrix)
                m[3] = target[0]
                m[7] = target[1]
                m[11] = target[2]
                built[role] = {"pos": list(target), "rot": [0.0, 0.0, 0.0], "matrix": m}
            tpose = built or None
        if self.tpose_mode == "calibrated":
            if self._world_offsets is None:
                self._compute_world_offsets()
            built = {}
            for role, woff in (self._world_offsets or {}).items():
                dev = devices.get(role)
                if dev is None or not getattr(dev, "matrix", None):
                    continue
                m = list(dev.matrix)
                m[3] += woff[0]
                m[7] += woff[1]
                m[11] += woff[2]
                built[role] = {"pos": [m[3], m[7], m[11]], "rot": [0.0, 0.0, 0.0], "matrix": m}
            tpose = built or None
        if self.tpose_mode == "probe":
            offs = (self._probe_current or {}).get("offsets") or {}
            hmd_dev = devices.get("HMD")
            rx, ry, rz = 1.0, 0.0, 0.0
            ux, uy, uz = 0.0, 1.0, 0.0
            fx, fy, fz = 0.0, 0.0, -1.0
            if hmd_dev is not None and getattr(hmd_dev, "matrix", None):
                hm = hmd_dev.matrix
                rx, ry, rz = hm[0], hm[4], hm[8]
                ux, uy, uz = hm[1], hm[5], hm[9]
                fx, fy, fz = -hm[2], -hm[6], -hm[10]
            built = {}
            for role, off in offs.items():
                dev = devices.get(role)
                if dev is None:
                    continue
                ox, oy, oz = (float(v) for v in off)
                wx = rx * ox + ux * oy + fx * oz
                wy = ry * ox + uy * oy + fy * oz
                wz = rz * ox + uz * oy + fz * oz
                m = list(dev.matrix)
                m[3] += wx
                m[7] += wy
                m[11] += wz
                built[role] = {"pos": [m[3], m[7], m[11]], "rot": [0.0, 0.0, 0.0], "matrix": m}
            tpose = built or None
        if self.tpose_mode == "mirror":
            from .tpose import build_tpose_mirror

            tpose = build_tpose_mirror(devices) or None
        if self.tpose_mode == "devices":
            tpose = build_tpose_from_devices(devices)
        system = self.source.system
        if not tpose:
            if system is None:
                return False
            try:
                import openvr

                poses = (openvr.TrackedDevicePose_t * openvr.k_unMaxTrackedDeviceCount)()
                system.getDeviceToAbsoluteTrackingPose(self.universe, 0.0, poses)
                if not poses[0].bPoseIsValid:
                    return False
                m = poses[0].mDeviceToAbsoluteTracking.m
            except Exception:
                return False
            hmd = (m[0][3], m[1][3], m[2][3])
            yaw = math.degrees(math.atan2(-m[0][2], -m[2][2]))
            height = self.player_height()
            if self.avatar_eye_height:
                height = self.avatar_eye_height / 0.94
            if self.tpose_mode == "standable":
                if self._standable_model is None:
                    try:
                        import json as _json

                        with open(self.standable_model_path, encoding="utf-8") as fh:
                            self._standable_model = _json.load(fh)
                        print(f"[calib] standable body model loaded from {self.standable_model_path}")
                    except Exception as exc:  # noqa: BLE001
                        print(f"[calib] cannot load standable model ({exc})")
                        self._standable_model = {}
                if self._standable_model:
                    def _ry(ang):
                        c, s = math.cos(ang), math.sin(ang)
                        return [[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]]

                    Ry = _ry(math.atan2(m[0][2], m[2][2]))
                    tpose = {}
                    for role, data in self._standable_model.items():
                        off = data["pos"]
                        Rl = data["rot"]
                        pos = [
                            hmd[0] + Ry[0][0] * off[0] + Ry[0][2] * off[2],
                            data.get("abs_y", hmd[1] + off[1]),
                            hmd[2] + Ry[2][0] * off[0] + Ry[2][2] * off[2],
                        ]
                        Rw = [[sum(Ry[i][k] * Rl[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
                        matrix = [
                            Rw[0][0], Rw[0][1], Rw[0][2], pos[0],
                            Rw[1][0], Rw[1][1], Rw[1][2], pos[1],
                            Rw[2][0], Rw[2][1], Rw[2][2], pos[2],
                        ]
                        tpose[role] = {"pos": pos, "rot": [0.0, 0.0, 0.0], "matrix": matrix}
            if self.tpose_mode == "fbx":
                from .fbx_rig import load_bones
                from .tpose import build_tpose_fbx_axes

                if self._fbx_bones is None:
                    try:
                        self._fbx_bones = load_bones(self.avatar_fbx)
                        print(f"[calib] avatar bones loaded from {self.avatar_fbx}")
                    except Exception as exc:  # noqa: BLE001
                        print(f"[calib] cannot parse avatar FBX ({exc}); falling back to world model")
                        self._fbx_bones = {}
                if self._fbx_bones:
                    scale = 1.0 / self.tracking_scale if self.tracking_scale else 0.9114
                    eye = self._fbx_bones.get("_EYE", (0.0, 1.731, 0.038))
                    right = (m[0][0], m[1][0], m[2][0])
                    up = (m[0][1], m[1][1], m[2][1])
                    forward = (-m[0][2], -m[1][2], -m[2][2])
                    tpose = build_tpose_fbx_axes(self._fbx_bones, hmd, right, up, forward, scale, tuple(eye))
            if self.tpose_mode == "proportions":
                from .tpose import build_tpose_from_proportions

                if self._proportions is None:
                    try:
                        import json

                        with open(self.default_proportions_path, encoding="utf-8") as fh:
                            self._proportions = json.load(fh)
                        print(f"[calib] built-in body proportions loaded from {self.default_proportions_path}")
                    except Exception as exc:  # noqa: BLE001
                        print(f"[calib] cannot load proportions ({exc}); falling back to avatar model")
                        self._proportions = {}
                if self._proportions:
                    if self.tpose_mode == "hybrid":
                        from .tpose import build_tpose_hybrid

                        tpose = build_tpose_hybrid(self._proportions, devices, (hmd[0], hmd[2]), yaw)
                    else:
                        tpose = build_tpose_from_proportions(self._proportions, (hmd[0], hmd[2]), yaw)
            if not tpose:
                if self.tpose_mode == "avatar":
                    from .tpose import build_tpose_avatar

                    tpose = build_tpose_avatar(hmd, yaw, height, devices)
                else:
                    tpose = build_tpose_world(hmd, yaw, height)
                    # Use real knee tracker positions so VRChat does not pick the
                    # SlimeVR knee instead of ours during calibration.
                    for role in ("LEFT_KNEE", "RIGHT_KNEE", "WAIST"):
                        dev = devices.get(role)
                        if dev is not None and role in tpose:
                            tpose[role]["pos"] = [
                                float(dev.position[0]),
                                float(dev.position[1]),
                                float(dev.position[2]),
                            ]
        if tpose and self.sweep and time.monotonic() < self.calibration_until:
            elapsed = time.monotonic() - self._calib_start
            waist_y = 0.95 + 0.15 * math.sin(2.0 * math.pi * elapsed / 8.0)
            self._sweep_y = waist_y
            tpose["WAIST"]["pos"][1] = waist_y
            self._sweep_n = getattr(self, "_sweep_n", 0) + 1
            if self._sweep_n % 12 == 0:
                print(f"[calib] sweep waist_y={waist_y:.3f}")
        if tpose:
            tpose = {
                role: pose
                for role, pose in tpose.items()
                if role in devices
            }
        views = []
        for role, vr_index in index.items():
            pose = tpose.get(role)
            if not pose:
                views.append((vr_index - 1, False, [0.0] * 12))
                continue
            if "matrix" in pose:
                mat = list(pose["matrix"])
                views.append((vr_index - 1, True, mat))
            else:
                mat = pose_to_matrix(pose["pos"], pose["rot"], ovr=False)
                views.append((vr_index - 1, True, mat))
        if self.pipe is not None and self.pipe.connected:
            if self.pipe.write(pack_frame(views)):
                self.sent_frames += 1
                if not getattr(self, "_tpose_logged", False):
                    self._tpose_logged = True
                    print(
                        f"[calib] feeding symmetrized T-pose ({sum(1 for _role, valid, _m in views if valid)} trackers)"
                    )
                return True
            elif not getattr(self, "_tpose_fail_logged", False):
                self._tpose_fail_logged = True
                print("[calib] T-pose write failed (pipe broken)")
        elif not getattr(self, "_tpose_nopipe_logged", False):
            self._tpose_nopipe_logged = True
            print("[calib] T-pose skipped: pipe not connected")
        return False

    # -- profiles ---------------------------------------------------------
    def profile(self) -> dict:
        profiles = self.config["profiles"]
        # 1) exact avatar match
        if self.avatar_id:
            for key, profile in profiles.items():
                if profile.get("avatar_id") == self.avatar_id:
                    return profile
        # 2) default profile
        return profiles.get("default") or next(iter(profiles.values()))

    def handle_osc(self) -> None:
        for address, args in self.listener.poll():
            if address == "/avatar/change" and args and isinstance(args[0], str):
                new_id = args[0]
                if new_id != self.avatar_id:
                    self.avatar_id = new_id
                    print(f"[avatar] {new_id} -> profile '{self.profile().get('name')}'")
            elif address == "/avatar/change":
                pass

    # -- main loop --------------------------------------------------------
    def run(self) -> None:
        self.source.connect()
        print(f"VRChat OSC bridge: sending to {self.host}:9000, rate {self.rate:.0f} Hz")
        if not self.listener.available:
            print(f"[warn] cannot listen on :9001 ({self.listener.error}) - avatar auto-switch disabled")
        if self.pipe is not None:
            self.pipe.create()
            print("driver sink: waiting for FBT Relay driver on \\\\.\\pipe\\fbtrelay")
        if self.sink == "driver":
            threading.Thread(target=self.watch_vrchat_log, daemon=True, name="vrchat-log").start()
        self.running = True
        self._load_custom_offsets()
        frame_time = 1.0 / self.rate
        next_frame = time.monotonic()
        try:
            while self.running:
                self.handle_osc()
                profile = self.profile()
                index = profile.get("vrchat_index", {})
                offsets = profile.get("offsets", {})
                devices = self.source.update_poses()
                self.last_devices = devices

                if self.pipe is not None and not self.pipe.connected:
                    now_pipe = time.monotonic()
                    if now_pipe >= self._next_pipe_try:
                        self.pipe.connect(timeout=0.05)
                        self._next_pipe_try = now_pipe + 1.0

                if self.sink == "driver":
                    if self.takeover:
                        in_calibration = self.force_tpose or (
                            self.use_synthetic_tpose and time.monotonic() < self.calibration_until
                        )
                        if in_calibration:
                            # The forked SlimeVR driver applies these matrices
                            # to the original human:// trackers.  They use the
                            # fixed slot order of the pipe protocol.
                            self._send_calibration_tpose(DEFAULT_VRCHAT_INDEX)
                    elif (
                        (self.force_tpose or self.use_synthetic_tpose and time.monotonic() < self.calibration_until)
                        and self._send_calibration_tpose(index)
                    ):
                        pass
                    else:
                        self.send_to_driver(devices, profile)
                else:
                    global_offsets_enabled = bool(
                        (self._custom_offsets or {}).get("enabled", True)
                    )
                    for role, device in devices.items():
                        if role == "HMD":
                            continue
                        vr_index = index.get(role)
                        if not vr_index:
                            continue
                        off = (
                            offsets.get(role, {})
                            if role in self._enabled_roles and global_offsets_enabled
                            else {}
                        )
                        pos = [device.position[i] + float(off.get("pos", [0, 0, 0])[i]) for i in range(3)]
                        if profile.get("send_rotation", True):
                            rot = [device.rotation_euler[i] + float(off.get("rot", [0, 0, 0])[i]) for i in range(3)]
                        else:
                            rot = [0.0, 0.0, 0.0]

                        self.sender.send(
                            encode_message(f"/tracking/trackers/{vr_index}/position", *pos),
                            encode_message(f"/tracking/trackers/{vr_index}/rotation", *rot),
                        )
                        self.sent_frames += 1

                now = time.monotonic()
                if now - self._custom_check >= 0.3:
                    self._custom_check = now
                    self._load_custom_offsets()
                if now - self._roles_check >= 0.5:
                    self._roles_check = now
                    self._reload_settings_roles()
                if now - self._status_write >= 0.5:
                    self._status_write = now
                    self._write_bridge_status(profile, devices)
                if now - self.last_status >= 5.0:
                    self.last_status = now
                    roles = ", ".join(sorted(k for k in devices if k != "HMD")) or "none"
                    print(f"[status] trackers: {roles} | avatar: {self.avatar_id or '-'} | profile: {profile.get('name')}")

                next_frame += frame_time
                sleep = next_frame - time.monotonic()
                if sleep > 0:
                    time.sleep(sleep)
                else:
                    next_frame = time.monotonic()
        except KeyboardInterrupt:
            print("stopping...")
        finally:
            self.stop()

    def stop(self) -> None:
        self.running = False
        self.listener.close()
        self.source.disconnect()
