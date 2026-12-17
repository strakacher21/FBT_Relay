"""Pose math: VRChat/Unity euler (Y*X*Z) -> quaternion -> 3x4 matrix for the driver."""
from __future__ import annotations

import math
from typing import List, Sequence, Tuple


def euler_deg_to_quat(rx: float, ry: float, rz: float) -> Tuple[float, float, float, float]:
    hx, hy, hz = map(math.radians, (rx, ry, rz))
    sx, cx = math.sin(hx / 2.0), math.cos(hx / 2.0)
    sy, cy = math.sin(hy / 2.0), math.cos(hy / 2.0)
    sz, cz = math.sin(hz / 2.0), math.cos(hz / 2.0)

    # Unity order: q = Y * X * Z
    qx = (sx * cy * cz + cx * sy * sz)
    qy = (cx * sy * cz - sx * cy * sz)
    qz = (cx * cy * sz - sx * sy * cz)
    qw = (cx * cy * cz + sx * sy * sz)
    return qx, qy, qz, qw


def quat_to_matrix(q: Sequence[float]) -> List[float]:
    x, y, z, w = q
    xx, yy, zz = x * x, y * y, z * z
    xy, xz, yz = x * y, x * z, y * z
    wx, wy, wz = w * x, w * y, w * z
    return [
        1 - 2 * (yy + zz), 2 * (xy - wz), 2 * (xz + wy),
        2 * (xy + wz), 1 - 2 * (xx + zz), 2 * (yz - wx),
        2 * (xz - wy), 2 * (yz + wx), 1 - 2 * (xx + yy),
    ]


def pose_to_matrix(pos: Sequence[float], euler_deg: Sequence[float], ovr: bool = False) -> List[float]:
    q = euler_deg_to_quat(euler_deg[0], euler_deg[1], euler_deg[2])
    if ovr:
        # convert Unity-style orientation (local +Z forward) to OpenVR (-Z forward)
        q = quat_mul(q, (0.0, 1.0, 0.0, 0.0))
    r = quat_to_matrix(q)
    return [r[0], r[1], r[2], pos[0], r[3], r[4], r[5], pos[1], r[6], r[7], r[8], pos[2]]


def quat_from_matrix3(m: Sequence[Sequence[float]]) -> Tuple[float, float, float, float]:
    """Rotation matrix (3x3) -> quaternion (x, y, z, w)."""
    r00, r01, r02 = m[0]
    r10, r11, r12 = m[1]
    r20, r21, r22 = m[2]
    trace = r00 + r11 + r22
    if trace > 0.0:
        s = math.sqrt(trace + 1.0) * 2.0
        w = 0.25 * s
        x = (r21 - r12) / s
        y = (r02 - r20) / s
        z = (r10 - r01) / s
    elif r00 > r11 and r00 > r22:
        s = math.sqrt(1.0 + r00 - r11 - r22) * 2.0
        w = (r21 - r12) / s
        x = 0.25 * s
        y = (r01 + r10) / s
        z = (r02 + r20) / s
    elif r11 > r22:
        s = math.sqrt(1.0 + r11 - r00 - r22) * 2.0
        w = (r02 - r20) / s
        x = (r01 + r10) / s
        y = 0.25 * s
        z = (r12 + r21) / s
    else:
        s = math.sqrt(1.0 + r22 - r00 - r11) * 2.0
        w = (r10 - r01) / s
        x = (r02 + r20) / s
        y = (r12 + r21) / s
        z = 0.25 * s
    return x, y, z, w


def quat_mul(a: Sequence[float], b: Sequence[float]) -> Tuple[float, float, float, float]:
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    )


def rotate_vec(q: Sequence[float], v: Sequence[float]) -> Tuple[float, float, float]:
    """Rotate vector v by quaternion q."""
    x, y, z, w = q
    vx, vy, vz = v
    # t = 2 * cross(q.xyz, v)
    tx = 2.0 * (y * vz - z * vy)
    ty = 2.0 * (z * vx - x * vz)
    tz = 2.0 * (x * vy - y * vx)
    return (
        vx + w * tx + (y * tz - z * ty),
        vy + w * ty + (z * tx - x * tz),
        vz + w * tz + (x * ty - y * tx),
    )


def quat_to_euler_deg(q: Sequence[float]) -> Tuple[float, float, float]:
    """Quaternion -> Euler degrees in Unity order (Y * X * Z)."""
    r = quat_to_matrix(q)
    m00, m01, m02 = r[0], r[1], r[2]
    m10, m11, m12 = r[3], r[4], r[5]
    m20, m21, m22 = r[6], r[7], r[8]
    sin_x = max(-1.0, min(1.0, -m12))
    x = math.asin(sin_x)
    if abs(sin_x) < 0.9999:
        y = math.atan2(m02, m22)
        z = math.atan2(m10, m11)
    else:
        y = math.atan2(-m20, m00)
        z = 0.0
    return (math.degrees(x), math.degrees(y), math.degrees(z))
