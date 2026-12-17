"""OSC bridge: SlimeVR's VRChat-OSC output -> calibration offsets -> VRChat.

Single source of full-body tracking: SlimeVR sends the tracker poses, we apply
per-tracker offsets and forward them to VRChat. No SteamVR FBT devices are
involved, so VRChat does not see duplicate trackers.

SlimeVR emits OSC bundles at a high rate; we keep the latest value per address
and re-send at a fixed rate (default 72 Hz) to keep VRChat's load predictable.
"""
from __future__ import annotations

import math
import time
from typing import Dict

from .config import load_config
from .osc import OscSender, encode_message
from .roles import DEFAULT_VRCHAT_INDEX


def _index_to_role() -> Dict[int, str]:
    return {index: role for role, index in DEFAULT_VRCHAT_INDEX.items()}


class OscBridge:
    def __init__(self, listen_port: int = 9100, host: str = "127.0.0.1", rate: float = 72.0, sink: str = "osc") -> None:
        from .osc_source import SlimeVrOscSource

        self.host = host
        self.rate = max(10.0, min(144.0, rate))
        self.sink = sink
        self.source = SlimeVrOscSource(host, listen_port)
        self.sender = OscSender(host, 9000)
        self.pipe = None
        if sink == "driver":
            from .pipe_server import PipeServer

            self.pipe = PipeServer()
        self._vr = None
        self._vrsys = None
        if sink == "driver":
            try:
                import openvr

                self._vr = openvr.init(openvr.VRApplication_Background)
                self._vrsys = openvr.VRSystem()
            except Exception:
                self._vr = None
                self._vrsys = None
        self.config = load_config()
        self.index_to_role = _index_to_role()
        self.running = False
        self.last_status = 0.0
        self.forwarded = 0
        self.state: Dict[str, list] = {}
        self.seen_roles = set()
        self.listen_port = listen_port
        # When set (role -> {'pos': [...], 'rot': [...]}), these poses are sent
        # instead of the live trackers (used during VRChat calibration).
        self.override: Dict[str, dict] | None = None
        self._next_pipe_try = 0.0

    def send_to_driver(self) -> None:
        import os

        from .pipe_server import pack_frame
        from .pose_math import (
            euler_deg_to_quat,
            pose_to_matrix,
            quat_from_matrix3,
            quat_mul,
            quat_to_euler_deg,
            rotate_vec,
        )

        views = []
        profile = self.profile()
        offsets = profile.get("offsets", {})
        skip = {r for r in os.environ.get("VRCAL_SKIP_ROLES", "").split(",") if r}
        raw_mode = os.environ.get("VRCAL_RAW") == "1"

        # SlimeVR emits head-relative poses; convert them to SteamVR world space
        # with the HMD pose (position + full rotation).
        hmd_pos = None
        hmd_q = None
        head = self.state.get("/tracking/trackers/head/position")
        head_rel = (float(head[0]), float(head[1]), float(head[2])) if head and len(head) >= 3 else (0.0, 0.0, 0.0)
        if self._vrsys is not None:
            try:
                import openvr

                poses = (openvr.TrackedDevicePose_t * openvr.k_unMaxTrackedDeviceCount)()
                self._vrsys.getDeviceToAbsoluteTrackingPose(openvr.TrackingUniverseStanding, 0.0, poses)
                if poses[0].bPoseIsValid:
                    m = poses[0].mDeviceToAbsoluteTracking.m
                    hmd_pos = (m[0][3], m[1][3], m[2][3])
                    hmd_q = quat_from_matrix3(
                        ((m[0][0], m[0][1], m[0][2]), (m[1][0], m[1][1], m[1][2]), (m[2][0], m[2][1], m[2][2]))
                    )
            except Exception:
                hmd_pos = None
                hmd_q = None

        def to_world(pos, rot):
            if raw_mode:
                return [float(v) for v in pos], [float(v) for v in rot]
            if hmd_q is None or hmd_pos is None:
                return [float(v) for v in pos], [float(v) for v in rot]
            absolute = abs(head_rel[1]) > 0.3
            if absolute:
                # SlimeVR world: align its body frame with the SteamVR HMD.
                hips_rot = self.state.get("/tracking/trackers/1/rotation")
                body_yaw = float(hips_rot[1]) if hips_rot and len(hips_rot) >= 3 else 0.0
                m00, m02 = hmd_q[0], hmd_q[2]
                # yaw of the HMD from its quaternion
                hmd_yaw = math.degrees(math.atan2(2.0 * (hmd_q[3] * hmd_q[1] + hmd_q[0] * hmd_q[2]),
                                                  1.0 - 2.0 * (hmd_q[1] ** 2 + hmd_q[2] ** 2)))
                delta = hmd_yaw - body_yaw
                rad = math.radians(delta)
                cos_d, sin_d = math.cos(rad), math.sin(rad)
                rel = [pos[i] - head_rel[i] for i in range(3)]
                rx = rel[0] * cos_d + rel[2] * sin_d
                rz = -rel[0] * sin_d + rel[2] * cos_d
                world_pos = [hmd_pos[0] + rx, hmd_pos[1] + rel[1], hmd_pos[2] + rz]
                world_rot = [rot[0], rot[1] + delta, rot[2]]
                return world_pos, world_rot
            rel = [pos[i] - head_rel[i] for i in range(3)]
            rotated = rotate_vec(hmd_q, rel)
            world_pos = [hmd_pos[i] + rotated[i] for i in range(3)]
            world_q = quat_mul(hmd_q, euler_deg_to_quat(rot[0], rot[1], rot[2]))
            world_rot = list(quat_to_euler_deg(world_q))
            return world_pos, world_rot

        for index in range(1, 9):
            role = self.index_to_role.get(index)
            if not role:
                continue
            if role in skip:
                views.append((index - 1, False, [0.0] * 12))
                continue
            if self.override and role in self.override:
                pose = self.override[role]
                pos = list(pose.get("pos", [0.0, 0.0, 0.0]))
                rot = list(pose.get("rot", [0.0, 0.0, 0.0]))
            else:
                pos_raw = self.state.get(f"/tracking/trackers/{index}/position")
                if not pos_raw or len(pos_raw) < 3:
                    views.append((index - 1, False, [0.0] * 12))
                    continue
                rot_raw = self.state.get(f"/tracking/trackers/{index}/rotation") or [0.0, 0.0, 0.0]
                off = offsets.get(role, {})
                pos = [float(pos_raw[i]) + float(off.get("pos", [0.0, 0.0, 0.0])[i]) for i in range(3)]
                rot = [float(rot_raw[i]) + float(off.get("rot", [0.0, 0.0, 0.0])[i]) for i in range(3)]
                self.seen_roles.add(role)
            world_pos, world_rot = to_world(pos, rot)
            views.append((index - 1, True, pose_to_matrix(world_pos, world_rot, ovr=False)))

        if self.pipe is not None and self.pipe.connected:
            if self.pipe.write(pack_frame(views)):
                self.forwarded += 1
            else:
                # driver restarted or pipe broke: recreate and wait for reconnect
                self.pipe.reconnect()

    def profile(self) -> dict:
        profiles = self.config["profiles"]
        return profiles.get(self.config.get("active", "default")) or next(iter(profiles.values()))

    def apply(self, role: str, kind: str, args: list) -> list:
        off = self.profile().get("offsets", {}).get(role)
        if not off or not args:
            return list(args)
        delta = off.get("pos" if kind == "position" else "rot", [0.0, 0.0, 0.0])
        return [float(args[i]) + float(delta[i]) for i in range(min(3, len(args)))]

    def send_state(self) -> None:
        if self.sink == "driver" and self.pipe is not None:
            self.send_to_driver()
            return
        for address, args in list(self.state.items()):
            parts = address.split("/")
            if len(parts) != 5 or parts[1] != "tracking" or parts[2] != "trackers":
                continue
            target, kind = parts[3], parts[4]
            if target == "head":
                self.sender.send(encode_message(address, *args))
                self.forwarded += 1
                continue
            if not target.isdigit():
                continue
            role = self.index_to_role.get(int(target))
            if not role:
                continue
            if self.override and role in self.override:
                pose = self.override[role]
                values = pose.get("pos", [0.0, 0.0, 0.0]) if kind == "position" else pose.get("rot", [0.0, 0.0, 0.0])
                self.sender.send(encode_message(address, *values))
                self.forwarded += 1
                continue
            values = self.apply(role, kind, args)
            self.sender.send(encode_message(address, *values))
            self.forwarded += 1
            self.seen_roles.add(role)

    def run(self) -> None:
        profile = self.profile()
        print(f"OSC bridge: SlimeVR :{self.listen_port} -> VRChat :9000 at {self.rate:.0f} Hz "
              f"(profile '{profile.get('name')}')")
        self.running = True
        tick = 1.0 / self.rate
        next_send = time.monotonic()
        times = 0
        try:
            if self.pipe is not None:
                self.pipe.create()
            while self.running:
                for address, args in self.source.poll():
                    self.state[address] = args

                now = time.monotonic()
                if self.pipe is not None and not self.pipe.connected and now >= self._next_pipe_try:
                    self.pipe.connect(timeout=0.05)
                    self._next_pipe_try = now + 1.0

                if now >= next_send:
                    self.send_state()
                    next_send = now + tick

                if now - self.last_status >= 5.0:
                    self.last_status = now
                    roles = ", ".join(sorted(self.seen_roles)) or "none"
                    print(f"[status] forwarded={self.forwarded} src_packets={self.source.received} roles: {roles}")
                time.sleep(0.001)
        except KeyboardInterrupt:
            print("stopping...")
        finally:
            self.source.close()
