"""Build an idealized T-pose from the current tracker stream.

During VRChat calibration we feed this synthetic skeleton instead of the real
trackers: it is symmetric, arms horizontal, legs straight. VRChat then maps the
bones cleanly and finishes calibration; afterwards the real trackers resume.
"""
from __future__ import annotations

import math
from typing import Dict, Tuple

Vec3 = Tuple[float, float, float]


def _sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _add(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _mul(a: Vec3, s: float) -> Vec3:
    return (a[0] * s, a[1] * s, a[2] * s)


def _norm(a: Vec3) -> Vec3:
    length = math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])
    if length < 1e-6:
        return (0.0, 0.0, 0.0)
    return (a[0] / length, a[1] / length, a[2] / length)


def build_tpose(positions: Dict[str, Vec3]) -> Dict[str, Dict[str, list]]:
    """Return role -> {'pos': [x,y,z], 'rot': [0, yaw, 0]} for the 8 VRChat trackers."""
    hips = positions.get("WAIST") or positions.get("CHEST")
    chest = positions.get("CHEST") or hips
    lf = positions.get("LEFT_FOOT")
    rf = positions.get("RIGHT_FOOT")
    lk = positions.get("LEFT_KNEE")
    rk = positions.get("RIGHT_KNEE")
    le = positions.get("LEFT_ELBOW")
    re_ = positions.get("RIGHT_ELBOW")
    if not (hips and lf and rf):
        return {}

    # left-right axis from the feet, flattened to the floor
    axis = _norm((rf[0] - lf[0], 0.0, rf[2] - lf[2]))
    if axis == (0.0, 0.0, 0.0):
        axis = (1.0, 0.0, 0.0)
    stance = abs(rf[0] - lf[0]) + abs(rf[2] - lf[2])
    stance = max(0.18, min(0.5, stance))
    floor_y = min(lf[1], rf[1])
    hip_y = hips[1]

    def foot(sign: float) -> Vec3:
        return (hips[0] + axis[0] * stance * 0.5 * sign, floor_y, hips[2] + axis[2] * stance * 0.5 * sign)

    left_foot = foot(-1.0)
    right_foot = foot(1.0)

    def knee(sign: float) -> Vec3:
        base = left_foot if sign < 0 else right_foot
        y = base[1] + (hip_y - base[1]) * 0.47
        return (base[0], y, base[2])

    left_knee = knee(-1.0)
    right_knee = knee(1.0)

    shoulder_y = ((le[1] + re_[1]) * 0.5) if (le and re_) else hip_y + (chest[1] - hip_y) * 0.9
    arm = 0.0
    if le and re_:
        arm = math.sqrt((le[0] - re_[0]) ** 2 + (le[2] - re_[2]) ** 2) * 0.5
    arm = max(0.25, min(0.5, arm))
    left_elbow = (hips[0] - axis[0] * arm, shoulder_y, hips[2] - axis[2] * arm)
    right_elbow = (hips[0] + axis[0] * arm, shoulder_y, hips[2] + axis[2] * arm)
    chest_pos = (hips[0], hip_y + (chest[1] - hip_y), hips[2])

    return {
        "WAIST": {"pos": list(hips), "rot": [0.0, 0.0, 0.0]},
        "CHEST": {"pos": list(chest_pos), "rot": [0.0, 0.0, 0.0]},
        "LEFT_FOOT": {"pos": list(left_foot), "rot": [0.0, 0.0, 0.0]},
        "RIGHT_FOOT": {"pos": list(right_foot), "rot": [0.0, 0.0, 0.0]},
        "LEFT_KNEE": {"pos": list(left_knee), "rot": [0.0, 0.0, 0.0]},
        "RIGHT_KNEE": {"pos": list(right_knee), "rot": [0.0, 0.0, 0.0]},
        "LEFT_ELBOW": {"pos": list(left_elbow), "rot": [0.0, 0.0, 0.0]},
        "RIGHT_ELBOW": {"pos": list(right_elbow), "rot": [0.0, 0.0, 0.0]},
    }

def build_tpose_world(hmd, yaw_deg, height):
    """Idealized T-pose in SteamVR world space, anchored at the HMD."""
    h = max(1.2, min(2.1, height))
    rad = math.radians(yaw_deg)
    forward = (math.sin(rad), 0.0, math.cos(rad))
    right = (math.cos(rad), 0.0, -math.sin(rad))
    hx, hz = hmd[0], hmd[2]

    def at(side, y, depth=0.0):
        return [hx + right[0] * side + forward[0] * depth, y, hz + right[2] * side + forward[2] * depth]

    hip_y = 0.53 * h
    chest_y = 0.72 * h
    knee_y = 0.28 * h
    shoulder_y = 0.82 * h
    stance = 0.09 * h
    arm = 0.24 * h
    rot = [0.0, yaw_deg, 0.0]
    return {
        "WAIST": {"pos": at(0.0, hip_y), "rot": rot},
        "CHEST": {"pos": at(0.0, chest_y), "rot": rot},
        "LEFT_FOOT": {"pos": at(-stance, 0.0), "rot": rot},
        "RIGHT_FOOT": {"pos": at(stance, 0.0), "rot": rot},
        "LEFT_KNEE": {"pos": at(-stance, knee_y), "rot": rot},
        "RIGHT_KNEE": {"pos": at(stance, knee_y), "rot": rot},
        "LEFT_ELBOW": {"pos": at(-arm, shoulder_y), "rot": rot},
        "RIGHT_ELBOW": {"pos": at(arm, shoulder_y), "rot": rot},
    }

def build_tpose_from_devices(devices):
    """Symmetrized T-pose from the current real tracker poses (world space)."""
    def pos(role):
        d = devices.get(role)
        return list(d.position) if d else None

    def yaw(role, default=0.0):
        d = devices.get(role)
        if d and d.rotation_euler:
            return float(d.rotation_euler[1])
        return default

    hips = pos("WAIST") or pos("CHEST")
    if not hips:
        return {}
    chest = pos("CHEST") or hips
    lf, rf = pos("LEFT_FOOT"), pos("RIGHT_FOOT")
    lk, rk = pos("LEFT_KNEE"), pos("RIGHT_KNEE")
    le, re_ = pos("LEFT_ELBOW"), pos("RIGHT_ELBOW")

    body_yaw = yaw("WAIST", yaw("CHEST"))
    rad = math.radians(body_yaw)
    right = (math.cos(rad), 0.0, -math.sin(rad))
    hx, hz = hips[0], hips[2]

    def hip_y():
        return hips[1]

    foot_y = min((lf[1] if lf else 0.0), (rf[1] if rf else 0.0))
    stance = 0.18
    if lf and rf:
        stance = max(0.15, min(0.4, abs(lf[0] - rf[0]) + abs(lf[2] - rf[2])))
    knee_y = foot_y + (hip_y() - foot_y) * 0.46
    shoulder_y = hip_y() + (chest[1] - hip_y()) * 0.95
    arm = 0.5
    if le and re_:
        arm = max(0.35, min(0.9, abs(le[0] - re_[0]) + abs(le[2] - re_[2])))
    rot = [0.0, body_yaw, 0.0]

    def at(side, y):
        return [hx + right[0] * side, y, hz + right[2] * side]

    return {
        "WAIST": {"pos": [hx, hip_y(), hz], "rot": rot},
        "CHEST": {"pos": [hx, chest[1], hz], "rot": rot},
        "LEFT_FOOT": {"pos": at(-stance / 2, foot_y), "rot": rot},
        "RIGHT_FOOT": {"pos": at(stance / 2, foot_y), "rot": rot},
        "LEFT_KNEE": {"pos": at(-stance / 2, knee_y), "rot": rot},
        "RIGHT_KNEE": {"pos": at(stance / 2, knee_y), "rot": rot},
        "LEFT_ELBOW": {"pos": at(-arm / 2, shoulder_y), "rot": rot},
        "RIGHT_ELBOW": {"pos": at(arm / 2, shoulder_y), "rot": rot},
    }

def build_tpose_avatar(hmd, yaw_deg, height, devices):
    """Standing T-pose with the user's own proportions (stance/arm span), feet on the floor."""
    h = max(1.2, min(2.1, height))
    rad = math.radians(yaw_deg)
    right = (math.cos(rad), 0.0, -math.sin(rad))
    hx, hz = hmd[0], hmd[2]

    def dpos(role):
        d = devices.get(role)
        return list(d.position) if d is not None else None

    lf, rf = dpos("LEFT_FOOT"), dpos("RIGHT_FOOT")
    le, re_ = dpos("LEFT_ELBOW"), dpos("RIGHT_ELBOW")

    stance = 0.18
    if lf and rf:
        stance = abs(lf[0] - rf[0]) + abs(lf[2] - rf[2])
        stance = max(0.15, min(0.40, stance))
    arm = 0.45
    if le and re_:
        arm = abs(le[0] - re_[0]) + abs(le[2] - re_[2])
        arm = max(0.35, min(0.85, arm))

    hip_y = 0.53 * h
    chest_y = 0.72 * h
    knee_y = 0.28 * h
    shoulder_y = 0.82 * h
    rot = [0.0, yaw_deg, 0.0]

    def at(side, y):
        return [hx + right[0] * side, y, hz + right[2] * side]

    return {
        "WAIST": {"pos": at(0.0, hip_y), "rot": rot},
        "CHEST": {"pos": at(0.0, chest_y), "rot": rot},
        "LEFT_FOOT": {"pos": at(-stance / 2, 0.0), "rot": rot},
        "RIGHT_FOOT": {"pos": at(stance / 2, 0.0), "rot": rot},
        "LEFT_KNEE": {"pos": at(-stance / 2, knee_y), "rot": rot},
        "RIGHT_KNEE": {"pos": at(stance / 2, knee_y), "rot": rot},
        "LEFT_ELBOW": {"pos": at(-arm / 2, shoulder_y), "rot": rot},
        "RIGHT_ELBOW": {"pos": at(arm / 2, shoulder_y), "rot": rot},
    }

def build_tpose_from_proportions(proportions, anchor_xy, yaw_deg, scale=1.0):
    """Standing T-pose from SlimeVR body proportions (skeletonParts + userHeight)."""
    parts = {p["bone"]: float(p["value"]) for p in proportions.get("skeletonParts", [])}
    lower_leg = parts.get("LOWER_LEG", 0.495) * scale
    upper_leg = parts.get("UPPER_LEG", 0.416) * scale
    hip_bone = parts.get("HIP", 0.04) * scale
    waist = parts.get("WAIST", 0.198) * scale
    chest = parts.get("CHEST", 0.158) * scale
    upper_chest = parts.get("UPPER_CHEST", 0.158) * scale
    neck = parts.get("NECK", 0.099) * scale
    hips_width = parts.get("HIPS_WIDTH", 0.26) * scale
    shoulders_width = parts.get("SHOULDERS_WIDTH", 0.35) * scale
    upper_arm = parts.get("UPPER_ARM", 0.2575) * scale
    foot_len = parts.get("FOOT_LENGTH", 0.05) * scale

    ankle_y = foot_len  # ankle sits roughly at foot height
    knee_y = ankle_y + lower_leg
    hip_y = knee_y + upper_leg
    waist_y = hip_y + hip_bone + waist * 0.5
    chest_y = hip_y + hip_bone + waist + chest * 0.5
    shoulder_y = hip_y + hip_bone + waist + chest + upper_chest

    rad = math.radians(yaw_deg)
    right = (math.cos(rad), 0.0, -math.sin(rad))
    ax, az = anchor_xy

    def at(side, y):
        return [ax + right[0] * side, y, az + right[2] * side]

    stance = hips_width / 2.0
    arm = shoulders_width / 2.0 + upper_arm
    rot = [0.0, yaw_deg, 0.0]
    return {
        "WAIST": {"pos": at(0.0, waist_y), "rot": rot},
        "CHEST": {"pos": at(0.0, chest_y), "rot": rot},
        "LEFT_FOOT": {"pos": at(-stance, ankle_y), "rot": rot},
        "RIGHT_FOOT": {"pos": at(stance, ankle_y), "rot": rot},
        "LEFT_KNEE": {"pos": at(-stance, knee_y), "rot": rot},
        "RIGHT_KNEE": {"pos": at(stance, knee_y), "rot": rot},
        "LEFT_ELBOW": {"pos": at(-arm, shoulder_y), "rot": rot},
        "RIGHT_ELBOW": {"pos": at(arm, shoulder_y), "rot": rot},
    }

def build_tpose_hybrid(proportions, devices, anchor_xy, yaw_deg):
    """Proportions for widths/symmetry, real tracker heights for vertical placement."""
    base = build_tpose_from_proportions(proportions, anchor_xy, yaw_deg)

    def dpos(role):
        d = devices.get(role)
        return d.position if d is not None else None

    for role in ("WAIST", "CHEST", "LEFT_FOOT", "RIGHT_FOOT", "LEFT_KNEE", "RIGHT_KNEE", "LEFT_ELBOW", "RIGHT_ELBOW"):
        pos = dpos(role)
        if pos and role in base:
            base[role]["pos"][1] = float(pos[1])
    return base

def build_tpose_fbx(bones, anchor_xy, yaw_deg, scale=1.0):
    """Standing T-pose placed on the avatar's actual FBX bone positions."""
    rad = math.radians(yaw_deg)
    right = (math.cos(rad), 0.0, -math.sin(rad))
    forward = (math.sin(rad), 0.0, math.cos(rad))
    ax, az = anchor_xy

    def at(p):
        # FBX: +X is the character's left, +Y up, +Z forward
        x, y, z = p[0] * scale, p[1] * scale, p[2] * scale
        return [ax - right[0] * x + forward[0] * z, y, az - right[2] * x + forward[2] * z]

    rot = [0.0, yaw_deg, 0.0]
    return {role: {"pos": at(pos), "rot": rot} for role, pos in bones.items()}

def build_tpose_fbx_pinned(bones, hmd_pos, yaw_deg, scale=1.0, eye=(0.0, 1.731, 0.038)):
    """T-pose from FBX bones, with the avatar's eyes pinned to the HMD (VRChat behaviour)."""
    rad = math.radians(yaw_deg)
    right = (math.cos(rad), 0.0, -math.sin(rad))
    forward = (math.sin(rad), 0.0, math.cos(rad))
    ex, ey, ez = eye

    def at(p):
        # FBX: +X is the character's left, +Y up, +Z forward
        dx = -(p[0] - ex) * scale
        dy = (p[1] - ey) * scale
        dz = (p[2] - ez) * scale
        return [
            hmd_pos[0] + right[0] * dx + forward[0] * dz,
            hmd_pos[1] + dy,
            hmd_pos[2] + right[2] * dx + forward[2] * dz,
        ]

    rot = [0.0, yaw_deg, 0.0]
    return {role: {"pos": at(pos), "rot": rot} for role, pos in bones.items()}

def build_tpose_fbx_rot(bones, hmd_pos, yaw_deg, scale=1.0, eye=(0.0, 1.731, 0.038)):
    """FBX T-pose with bone rotations: positions pinned to HMD, orientations from the rig."""
    from .pose_math import euler_deg_to_quat, quat_from_matrix3, quat_to_euler_deg, quat_to_matrix

    rad = math.radians(yaw_deg)
    right = (math.cos(rad), 0.0, -math.sin(rad))
    forward = (math.sin(rad), 0.0, math.cos(rad))
    ex, ey, ez = eye
    q_yaw = euler_deg_to_quat(0.0, yaw_deg, 0.0)
    flat = quat_to_matrix(q_yaw)
    R_yaw = [[flat[i * 3 + j] for j in range(3)] for i in range(3)]

    def at(p):
        dx = -(p[0] - ex) * scale
        dy = (p[1] - ey) * scale
        dz = (p[2] - ez) * scale
        return [
            hmd_pos[0] + right[0] * dx + forward[0] * dz,
            hmd_pos[1] + dy,
            hmd_pos[2] + right[2] * dx + forward[2] * dz,
        ]

    def mul3(a, b):
        return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]

    out = {}
    for role, data in bones.items():
        if role.startswith("_"):
            continue
        R = data["rot"]
        # FBX +X is the character's left; mirror X into our right-handed-at-yaw-0 frame
        Rm = [[(-1 if i == 0 else 1) * R[i][j] * (-1 if j == 0 else 1) for j in range(3)] for i in range(3)]
        Rw = mul3(R_yaw, Rm)
        euler = quat_to_euler_deg(quat_from_matrix3(Rw))
        out[role] = {"pos": at(data["pos"]), "rot": list(euler)}
    return out

def build_tpose_mirror(devices):
    """Exact copy of the real trackers' poses: positions and raw matrices."""
    out = {}
    for role, dev in devices.items():
        if role == "HMD":
            continue
        matrix = getattr(dev, "matrix", None)
        if not matrix:
            continue
        out[role] = {"pos": list(dev.position), "rot": list(getattr(dev, "rot", [0.0, 0.0, 0.0])), "matrix": list(matrix)}
    return out

def build_tpose_fbx_axes(bones, hmd_pos, right, up, forward, scale=1.0, eye=(0.0, 1.731, 0.038)):
    """Avatar T-pose using explicit HMD axes (right/up/forward)."""
    ex, ey, ez = eye

    def at(p):
        dx = -(p[0] - ex) * scale
        dy = (p[1] - ey) * scale
        dz = (p[2] - ez) * scale
        return [
            hmd_pos[0] + right[0] * dx + up[0] * dy + forward[0] * dz,
            hmd_pos[1] + right[1] * dx + up[1] * dy + forward[1] * dz,
            hmd_pos[2] + right[2] * dx + up[2] * dy + forward[2] * dz,
        ]

    yaw = math.degrees(math.atan2(forward[0], forward[2]))
    rot = [0.0, yaw, 0.0]
    out = {}
    for role, data in bones.items():
        if role.startswith("_"):
            continue
        pos = data["pos"] if isinstance(data, dict) else data
        out[role] = {"pos": at(pos), "rot": rot}
    return out
