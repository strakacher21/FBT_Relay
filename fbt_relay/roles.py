"""Body roles, SlimeVR controller-type detection and VRChat OSC tracker indices."""
from __future__ import annotations

import re
from typing import Optional

# Canonical role keys used across the project.
ROLES = [
    "HMD",
    "WAIST",
    "CHEST",
    "LEFT_FOOT",
    "RIGHT_FOOT",
    "LEFT_KNEE",
    "RIGHT_KNEE",
    "LEFT_ELBOW",
    "RIGHT_ELBOW",
    "LEFT_HAND",
    "RIGHT_HAND",
]

# VRChat OSC tracker index -> role.
# Verified against a live VRChat session: VRChat assigns OSC trackers to bones by
# their positions, and SlimeVR emits them in this order:
#   1 hips, 2 left foot, 3 right foot, 4 left knee, 5 right knee, 6 chest,
#   7 left elbow, 8 right elbow
DEFAULT_VRCHAT_INDEX = {
    "WAIST": 1,
    "LEFT_FOOT": 2,
    "RIGHT_FOOT": 3,
    "LEFT_KNEE": 4,
    "RIGHT_KNEE": 5,
    "CHEST": 6,
    "LEFT_ELBOW": 7,
    "RIGHT_ELBOW": 8,
}

# SlimeVR driver reports controller types such as:
#   slimevr_tracker_chest, vive_tracker_left_foot, human://WAIST (old style)
_PATTERNS = [
    ("WAIST", re.compile(r"(waist|hip)")),
    ("CHEST", re.compile(r"chest")),
    ("LEFT_FOOT", re.compile(r"left[_/ ]?foot|left[_/ ]?ankle")),
    ("RIGHT_FOOT", re.compile(r"right[_/ ]?foot|right[_/ ]?ankle")),
    ("LEFT_KNEE", re.compile(r"left[_/ ]?knee")),
    ("RIGHT_KNEE", re.compile(r"right[_/ ]?knee")),
    ("LEFT_ELBOW", re.compile(r"left[_/ ]?(elbow|upper[_/ ]?arm)")),
    ("RIGHT_ELBOW", re.compile(r"right[_/ ]?(elbow|upper[_/ ]?arm)")),
    ("LEFT_HAND", re.compile(r"left[_/ ]?(hand|wrist)")),
    ("RIGHT_HAND", re.compile(r"right[_/ ]?(hand|wrist)")),
]


def role_from_controller_type(controller_type: str) -> Optional[str]:
    if not controller_type:
        return None
    value = controller_type.lower()
    for role, pattern in _PATTERNS:
        if pattern.search(value):
            return role
    return None


_REVERSED = [
    ("LEFT_FOOT", re.compile(r"foot[_/ ]?left")),
    ("RIGHT_FOOT", re.compile(r"foot[_/ ]?right")),
    ("LEFT_KNEE", re.compile(r"knee[_/ ]?left")),
    ("RIGHT_KNEE", re.compile(r"knee[_/ ]?right")),
    ("LEFT_ELBOW", re.compile(r"elbow[_/ ]?left")),
    ("RIGHT_ELBOW", re.compile(r"elbow[_/ ]?right")),
]


def role_from_serial(serial: str) -> Optional[str]:
    """Detect a role from serial strings like human://LEFT_FOOT, fbtrelay://CHEST, Foot Left."""
    if not serial:
        return None
    value = serial.lower()
    if "://" in value:
        value = value.split("://", 1)[1]
    value = value.replace("_", " ")
    for role, pattern in _PATTERNS:
        if pattern.search(value):
            return role
    for role, pattern in _REVERSED:
        if pattern.search(value):
            return role
    return None
