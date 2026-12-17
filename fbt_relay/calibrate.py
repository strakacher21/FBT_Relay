"""T-pose calibration: capture tracker poses and derive symmetry/straightness offsets.

The idea: SlimeVR's skeleton proportions are calibrated once and can be slightly
asymmetric (left/right), which makes VRChat's T-pose calibration fit the avatar
imperfectly. During VRChat's T-pose we can measure the real positions and compute
small per-tracker corrections so the tracked body becomes symmetric and flat.

This is a heuristic starting point; offsets stay editable in the profile.
"""
from __future__ import annotations

import time
from typing import Dict, List, Tuple

from .config import new_profile

PAIRS = [
    ("LEFT_FOOT", "RIGHT_FOOT"),
    ("LEFT_KNEE", "RIGHT_KNEE"),
    ("LEFT_ELBOW", "RIGHT_ELBOW"),
]


def _avg(samples: List[Tuple[float, float, float]]) -> Tuple[float, float, float]:
    if not samples:
        return (0.0, 0.0, 0.0)
    n = float(len(samples))
    return (
        sum(s[0] for s in samples) / n,
        sum(s[1] for s in samples) / n,
        sum(s[2] for s in samples) / n,
    )


def _eavg(samples: List[Tuple[float, float, float]]) -> Tuple[float, float, float]:
    """Average euler angles (fine for small angles around the T-pose)."""
    return _avg(samples)


def capture(source, duration: float = 2.0, hz: float = 60.0) -> Dict[str, dict]:
    """Collect averaged positions/rotations per role for `duration` seconds."""
    pos: Dict[str, List[Tuple[float, float, float]]] = {}
    rot: Dict[str, List[Tuple[float, float, float]]] = {}
    interval = 1.0 / hz
    end = time.monotonic() + duration
    while time.monotonic() < end:
        devices = source.update_poses()
        for role, device in devices.items():
            if role == "HMD":
                continue
            pos.setdefault(role, []).append(device.position)
            rot.setdefault(role, []).append(device.rotation_euler)
        time.sleep(interval)
    return {
        role: {"pos": _avg(pos[role]), "rot": _eavg(rot[role])}
        for role in pos
        if pos[role]
    }


def solve_symmetry(captured: Dict[str, dict], name: str = "Auto T-pose") -> dict:
    """Compute offsets that (a) mirror L/R pairs around the hip center and
    (b) flatten foot/knee/elbow rotations to the neutral pose."""
    profile = new_profile(name)
    offsets = profile["offsets"]

    hip = captured.get("WAIST") or captured.get("CHEST")
    mid_x = hip["pos"][0] if hip else 0.0

    for left, right in PAIRS:
        if left not in captured or right not in captured:
            continue
        lp, rp = captured[left]["pos"], captured[right]["pos"]
        # mirrored target for the right side around mid_x
        r_mirror = (2.0 * mid_x - rp[0], rp[1], rp[2])
        target_l = ((lp[0] + r_mirror[0]) * 0.5, (lp[1] + r_mirror[1]) * 0.5, (lp[2] + r_mirror[2]) * 0.5)
        target_r = r_mirror
        offsets[left]["pos"] = [target_l[i] - lp[i] for i in range(3)]
        offsets[right]["pos"] = [target_r[i] - rp[i] for i in range(3)]

        # straighten rotations relative to neutral forward (0, 0, 0)
        lr = captured[left]["rot"]
        rr = captured[right]["rot"]
        offsets[left]["rot"] = [-lr[0], -lr[1], -lr[2]]
        offsets[right]["rot"] = [-rr[0], -rr[1], -rr[2]]

    # waist/chest: keep as-is, only optionally center
    for role in ("WAIST", "CHEST"):
        if role in captured:
            offsets[role]["pos"] = [0.0, 0.0, 0.0]
            offsets[role]["rot"] = [0.0, 0.0, 0.0]

    profile["calibrated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    profile["calibration_samples"] = {role: list(values["pos"]) for role, values in captured.items()}
    return profile
