"""Build SlimeVR's virtual-tracker T-pose from a body-proportions export.

SlimeVR computes the poses of its shared (``human://``) trackers from a virtual
skeleton whose segment lengths come from the user's body-proportions file.
This module reproduces the T-pose (arms out) of those trackers so the calibration
reference no longer has to be captured from live tracking.

The formulas mirror SlimeVR-Server's ``SkeletonConfigManager.computeNodeOffset``
and the T-pose bone rotations in ``HumanSkeleton``:

* the head bone is at the HMD and points ``HEAD`` behind it;
* torso/leg tracker bones are vertical (identity in the HMD-yaw frame);
* elbows use a T-pose arm rotation (+/-90 degrees about the backward axis).
"""
from __future__ import annotations

import json
from typing import Dict, Iterable, Optional

MODEL_ROLES = (
    "WAIST",
    "CHEST",
    "LEFT_FOOT",
    "RIGHT_FOOT",
    "LEFT_KNEE",
    "RIGHT_KNEE",
    "LEFT_ELBOW",
    "RIGHT_ELBOW",
)

_IDENTITY = [1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0]
# Rotation about the body backward axis that turns a hanging arm into a
# horizontal T-pose arm.  Columns/rows are (right, up, backward).
_LEFT_ELBOW_T_POSE = [0.0, 1.0, 0.0, -1.0, 0.0, 0.0, 0.0, 0.0, 1.0]
_RIGHT_ELBOW_T_POSE = [0.0, -1.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0]


def _parts(proportions: dict) -> Optional[Dict[str, float]]:
    """Return skeleton dimensions if the export looks usable."""
    try:
        parts = {p["bone"]: float(p["value"]) for p in proportions.get("skeletonParts", [])}
    except (KeyError, TypeError, ValueError):
        return None
    required = {
        "NECK",
        "UPPER_CHEST",
        "CHEST",
        "WAIST",
        "HIP",
        "UPPER_LEG",
        "LOWER_LEG",
        "HEAD",
        "HIPS_WIDTH",
        "SHOULDERS_WIDTH",
        "SHOULDERS_DISTANCE",
        "UPPER_ARM",
        "FOOT_SHIFT",
        "FOOT_LENGTH",
    }
    if not required.issubset(parts):
        return None
    return parts


def model_offsets(proportions: dict) -> Dict[str, list]:
    """Return the SlimeVR virtual-tracker T-pose relative to the HMD.

    Coordinates are (right, up, forward) in the HMD's yaw-only frame.
    """
    parts = _parts(proportions)
    if parts is None:
        raise ValueError("body-proportions.json has no usable skeletonParts")

    neck = parts["NECK"]
    upper_chest = parts["UPPER_CHEST"]
    chest = parts["CHEST"]
    waist = parts["WAIST"]
    hip = parts["HIP"]
    upper_leg = parts["UPPER_LEG"]
    lower_leg = parts["LOWER_LEG"]
    head_shift = parts["HEAD"]
    hips_width = parts["HIPS_WIDTH"]
    shoulders_width = parts["SHOULDERS_WIDTH"]
    shoulders_distance = parts["SHOULDERS_DISTANCE"]
    upper_arm = parts["UPPER_ARM"]

    # SkeletonConfigManager.computeNodeOffset: HEAD is a forward/backward shift,
    # all torso/limb offsets are downward along -Y.
    waist_y = -(neck + upper_chest + chest + waist + hip)
    chest_y = -(neck + upper_chest + chest)
    shoulder_y = -(neck + shoulders_distance)
    knee_y = -(neck + upper_chest + chest + waist + hip + upper_leg)
    foot_y = -(neck + upper_chest + chest + waist + hip + upper_leg + lower_leg)
    stance = hips_width / 2.0
    elbow_x = shoulders_width / 2.0 + upper_arm
    # SlimeVR's +Z is the HMD's backward axis. The head bone's HEAD offset and
    # the lower-leg/foot offsets leave all computed trackers HEAD behind the HMD.
    forward = -head_shift

    return {
        "WAIST": [0.0, waist_y, forward],
        "CHEST": [0.0, chest_y, forward],
        "LEFT_FOOT": [-stance, foot_y, forward],
        "RIGHT_FOOT": [stance, foot_y, forward],
        "LEFT_KNEE": [-stance, knee_y, forward],
        "RIGHT_KNEE": [stance, knee_y, forward],
        "LEFT_ELBOW": [-elbow_x, shoulder_y, forward],
        "RIGHT_ELBOW": [elbow_x, shoulder_y, forward],
    }


def model_rotations() -> Dict[str, list]:
    """Tracker orientations of the virtual trackers in the T-pose.

    Values are row-major 3x3 matrices relative to the HMD-yaw frame.
    """
    rots = {role: list(_IDENTITY) for role in MODEL_ROLES}
    rots["LEFT_ELBOW"] = list(_LEFT_ELBOW_T_POSE)
    rots["RIGHT_ELBOW"] = list(_RIGHT_ELBOW_T_POSE)
    return rots


def load_proportions(path: str) -> Optional[dict]:
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    return data if _parts(data) is not None else None


def build_reference(
    proportions: dict,
    selection_offsets: Optional[dict] = None,
    roles: Optional[Iterable[str]] = None,
) -> tuple[dict, dict, set]:
    """Reference offsets/rotations for the model, with optional selection bias."""
    base = model_offsets(proportions)
    rots = model_rotations()
    wanted = set(roles) if roles is not None else set(MODEL_ROLES)
    selection_offsets = selection_offsets or {}
    offsets = {}
    for role, pos in base.items():
        if role not in wanted:
            continue
        d = selection_offsets.get(role) or [0.0, 0.0, 0.0]
        offsets[role] = [float(pos[i]) + float(d[i]) for i in range(3)]
    rotations = {role: rots[role] for role in offsets}
    return offsets, rotations, set(offsets)
