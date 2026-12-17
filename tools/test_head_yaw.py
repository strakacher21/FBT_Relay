"""Regression: HMD yaw must not shift live proxy poses."""
from __future__ import annotations

import json
import math
import os
import tempfile
from types import SimpleNamespace

tmp = tempfile.mkdtemp(prefix="fbt-relay-head-test-")
os.environ["APPDATA"] = os.path.join(tmp, "appdata")
custom = os.path.join(tmp, "custom_offsets.json")
roles = [
    "WAIST",
    "CHEST",
    "LEFT_FOOT",
    "RIGHT_FOOT",
    "LEFT_KNEE",
    "RIGHT_KNEE",
    "LEFT_ELBOW",
    "RIGHT_ELBOW",
]
with open(custom, "w", encoding="utf-8") as fh:
    json.dump(
        {
            "enabled": True,
            "offsets": {
                role: {"pos": [0.0, 0.0, -0.1], "rot": [0.0, 0.0, 0.0]}
                for role in roles
            },
        },
        fh,
    )
os.environ["VRCAL_CUSTOM_OFFSETS"] = custom

from fbt_relay.bridge import Bridge  # noqa: E402
from fbt_relay.roles import DEFAULT_VRCHAT_INDEX  # noqa: E402


def matrix(yaw: float, xyz: tuple[float, float, float]) -> tuple[float, ...]:
    angle = math.radians(yaw)
    c, s = math.cos(angle), math.sin(angle)
    return (
        c,
        0.0,
        s,
        xyz[0],
        0.0,
        1.0,
        0.0,
        xyz[1],
        -s,
        0.0,
        c,
        xyz[2],
    )


def devices(hmd_yaw: float) -> dict[str, SimpleNamespace]:
    result = {
        "HMD": SimpleNamespace(
            matrix=matrix(hmd_yaw, (0.0, 1.7, 0.0)), position=(0.0, 1.7, 0.0)
        ),
        "WAIST": SimpleNamespace(
            matrix=matrix(0.0, (0.0, 1.0, 0.1)), position=(0.0, 1.0, 0.1)
        ),
        "CHEST": SimpleNamespace(
            matrix=matrix(0.0, (0.0, 1.3, 0.1)), position=(0.0, 1.3, 0.1)
        ),
    }
    for index, role in enumerate(roles[2:], start=1):
        result[role] = SimpleNamespace(
            matrix=matrix(0.0, (0.1 * index, 0.5, 0.1)),
            position=(0.1 * index, 0.5, 0.1),
        )
    return result


class Pipe:
    connected = True

    def __init__(self) -> None:
        self.frames: list[bytes] = []

    def write(self, data: bytes) -> bool:
        self.frames.append(data)
        return True


def main() -> None:
    bridge = Bridge(rate=72)
    bridge.tpose_mode = "canonical"
    bridge._canonical_roles = set(roles)
    bridge._enabled_roles = list(roles)
    bridge._abs_offsets_hmd = {role: [0.0, 0.0, 0.0] for role in roles}
    bridge._abs_rotations = {
        role: [1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0] for role in roles
    }
    pipe = Pipe()
    bridge.pipe = pipe
    profile = {"vrchat_index": DEFAULT_VRCHAT_INDEX, "offsets": {}}
    bridge.send_to_driver(devices(0.0), profile)
    bridge.send_to_driver(devices(45.0), profile)
    assert len(pipe.frames) == 2
    assert pipe.frames[0] == pipe.frames[1], "HMD yaw changed the proxy frame"


if __name__ == "__main__":
    main()
    print("head yaw independence ok")
