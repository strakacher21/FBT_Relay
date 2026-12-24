#!/usr/bin/env python3
"""Record and compare original SlimeVR tracker poses with FBT Relay proxies.

The script only reads SteamVR poses (OpenVR background application); it does not
change any offsets.  Run it while moving the physical trackers, then inspect the
printed lag estimate and the JSONL capture in ``captures/``.

Examples:
    python tools/measure_pose_latency.py --seconds 30 --roles WAIST CHEST
    python tools/measure_pose_latency.py --analyze captures/pose_latency_....jsonl
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

try:
    import openvr
except ImportError:  # pragma: no cover - only needed for live capture
    openvr = None


TRACKER = "human://"
PROXY = "fbtrelay://"
UNIVERSES = (
    ("raw", "TrackingUniverseRawAndUncalibrated"),
    ("standing", "TrackingUniverseStanding"),
)


def quat_from_matrix(m) -> list[float]:
    """Matrix34 -> quaternion (x, y, z, w)."""
    r00, r01, r02 = float(m[0][0]), float(m[0][1]), float(m[0][2])
    r10, r11, r12 = float(m[1][0]), float(m[1][1]), float(m[1][2])
    r20, r21, r22 = float(m[2][0]), float(m[2][1]), float(m[2][2])
    trace = r00 + r11 + r22
    if trace > 0.0:
        s = math.sqrt(trace + 1.0) * 2.0
        qw = 0.25 * s
        qx = (r21 - r12) / s
        qy = (r02 - r20) / s
        qz = (r10 - r01) / s
    elif r00 > r11 and r00 > r22:
        s = math.sqrt(1.0 + r00 - r11 - r22) * 2.0
        qw = (r21 - r12) / s
        qx = 0.25 * s
        qy = (r01 + r10) / s
        qz = (r02 + r20) / s
    elif r11 > r22:
        s = math.sqrt(1.0 + r11 - r00 - r22) * 2.0
        qw = (r02 - r20) / s
        qx = (r01 + r10) / s
        qy = 0.25 * s
        qz = (r12 + r21) / s
    else:
        s = math.sqrt(1.0 + r22 - r00 - r11) * 2.0
        qw = (r10 - r01) / s
        qx = (r02 + r20) / s
        qy = (r12 + r21) / s
        qz = 0.25 * s
    return [qx, qy, qz, qw]


def describe_devices(system) -> list[dict]:
    devices = []
    for index in range(openvr.k_unMaxTrackedDeviceCount):
        try:
            cls = system.getTrackedDeviceClass(index)
        except Exception:
            continue
        if cls == openvr.TrackedDeviceClass_Invalid:
            continue
        info = {"index": index, "class": int(cls)}
        for key, prop in (
            ("serial", openvr.Prop_SerialNumber_String),
            ("controller_type", openvr.Prop_ControllerType_String),
            ("model", openvr.Prop_ModelNumber_String),
            ("tracking_system", openvr.Prop_TrackingSystemName_String),
        ):
            try:
                info[key] = system.getStringTrackedDeviceProperty(index, prop)
            except Exception:
                info[key] = ""
        devices.append(info)
    return devices


def match_pairs(devices: list[dict], roles: list[str]) -> dict:
    pairs = {role: {"source": None, "proxy": None} for role in roles}
    for device in devices:
        serial = device.get("serial", "")
        for role in roles:
            if serial == TRACKER + role:
                pairs[role]["source"] = device["index"]
            elif serial == PROXY + role:
                pairs[role]["proxy"] = device["index"]
    return pairs


def capture(args) -> Path:
    if openvr is None:
        raise SystemExit("openvr is not installed")
    system = openvr.init(openvr.VRApplication_Background)
    try:
        vrsystem = openvr.VRSystem()
        devices = describe_devices(vrsystem)
        pairs = match_pairs(devices, args.roles)
        missing = [
            f"{role}:{kind}"
            for role in args.roles
            for kind in ("source", "proxy")
            if pairs[role][kind] is None
        ]
        if len(missing) == len(args.roles) * 2:
            raise SystemExit(
                "Neither SlimeVR source trackers nor FBT Relay proxies were found. "
                "Is SteamVR running?"
            )
        if missing:
            print("[warn] missing devices: " + ", ".join(missing))

        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        meta = {
            "kind": "meta",
            "started_unix": time.time(),
            "seconds": args.seconds,
            "roles": args.roles,
            "pairs": pairs,
            "devices": devices,
        }
        indices = sorted(
            {i for role in args.roles for i in pairs[role].values() if i is not None}
        )
        universes = {
            name: getattr(openvr, const)
            for name, const in UNIVERSES
            if name in args.universes
        }
        poses = {
            name: (openvr.TrackedDevicePose_t * openvr.k_unMaxTrackedDeviceCount)()
            for name in universes
        }
        print(
            f"[capture] {args.seconds:.0f}s at {args.hz:.0f} Hz -> {out}\n"
            "Move / rotate the physical trackers now..."
        )
        t0 = time.perf_counter()
        deadline = t0 + args.seconds
        period = 1.0 / args.hz
        count = 0
        with out.open("w", encoding="utf-8") as fh:
            fh.write(json.dumps(meta, ensure_ascii=False) + "\n")
            next_at = t0
            while True:
                now = time.perf_counter()
                if now >= deadline:
                    break
                if now < next_at:
                    time.sleep(min(next_at - now, 0.002))
                    continue
                for name, universe in universes.items():
                    vrsystem.getDeviceToAbsoluteTrackingPose(universe, 0.0, poses[name])
                row = {"t": round(now - t0, 6)}
                for name in universes:
                    pack = {}
                    for index in indices:
                        pose = poses[name][index]
                        m = pose.mDeviceToAbsoluteTracking.m
                        q = quat_from_matrix(m)
                        pack[str(index)] = [
                            float(m[0][3]), float(m[1][3]), float(m[2][3]),
                            q[0], q[1], q[2], q[3],
                            float(pose.vVelocity.v[0]), float(pose.vVelocity.v[1]), float(pose.vVelocity.v[2]),
                            float(pose.vAngularVelocity.v[0]), float(pose.vAngularVelocity.v[1]), float(pose.vAngularVelocity.v[2]),
                            int(pose.bPoseIsValid), int(pose.bDeviceIsConnected),
                            int(pose.eTrackingResult),
                        ]
                    row[name] = pack
                fh.write(json.dumps(row, separators=(",", ":")) + "\n")
                count += 1
                next_at += period
                if now - next_at > 0.25:
                    next_at = now + period
        print(f"[capture] saved {count} samples")
        return out
    finally:
        try:
            openvr.shutdown()
        except Exception:
            pass


def _interp_uniform(times: np.ndarray, values: np.ndarray, grid: np.ndarray) -> np.ndarray:
    return np.column_stack(
        [np.interp(grid, times, values[:, i]) for i in range(values.shape[1])]
    )


def _normalize(signal: np.ndarray) -> np.ndarray | None:
    signal = signal - signal.mean(axis=0, keepdims=True)
    std = signal.std()
    if std < 1e-6:
        return None
    return signal / std


def _best_lag(
    times: np.ndarray,
    source: np.ndarray,
    proxy: np.ndarray,
    max_lag_s: float = 0.2,
    fs: float = 200.0,
) -> dict | None:
    grid = np.arange(0.0, min(times[-1], times[-1]), 1.0 / fs)
    if len(grid) < int(fs * 0.5):
        return None
    s = _interp_uniform(times, source, grid)
    p = _interp_uniform(times, proxy, grid)
    s = _normalize(s)
    p = _normalize(p)
    if s is None or p is None:
        return None
    max_shift = int(round(max_lag_s * fs))
    rows = []
    n = len(grid)
    for shift in range(-max_shift, max_shift + 1):
        if shift >= 0:
            a = s[: n - shift] if shift else s
            b = p[shift:] if shift else p
        else:
            a = s[-shift:]
            b = p[: n + shift]
        if len(a) < int(fs * 0.4):
            continue
        score = float((a * b).mean())
        rows.append((score, shift))
    if not rows:
        return None
    best_score, best_shift = max(rows)
    # Parabolic interpolation around the peak for sub-frame resolution.
    by_shift = dict((shift, score) for score, shift in rows)
    refine = best_shift
    if best_shift - 1 in by_shift and best_shift + 1 in by_shift:
        y0 = by_shift[best_shift - 1]
        y1 = best_score
        y2 = by_shift[best_shift + 1]
        denom = y0 - 2.0 * y1 + y2
        if abs(denom) > 1e-12:
            refine = best_shift + 0.5 * (y0 - y2) / denom
    return {
        "lag_ms": round(refine * 1000.0 / fs, 1),
        "correlation": round(best_score, 3),
    }


def _fields(values: np.ndarray, indices: list[int]) -> np.ndarray:
    return values[:, indices]


def _change_rate(times: np.ndarray, positions: np.ndarray, quats: np.ndarray) -> dict:
    if len(times) < 2:
        return {}
    dpos = np.linalg.norm(np.diff(positions, axis=0), axis=1)
    dots = np.abs(np.sum(quats[1:] * quats[:-1], axis=1))
    dang = 2.0 * np.arccos(np.clip(dots, -1.0, 1.0))
    changed = (dpos > 2e-4) | (dang > 2e-4)
    changed_at = times[1:][changed]
    if len(changed_at) < 2:
        return {"updates": int(len(changed_at)), "update_hz": 0.0, "median_interval_ms": None}
    gaps = np.diff(changed_at)
    return {
        "updates": int(len(changed_at)),
        "update_hz": round(float((len(changed_at) - 1) / (changed_at[-1] - changed_at[0])), 1),
        "median_interval_ms": round(float(np.median(gaps) * 1000.0), 1),
    }


def analyze(path: Path, roles: list[str] | None = None) -> dict:
    with path.open(encoding="utf-8") as fh:
        meta = json.loads(fh.readline())
        rows = [json.loads(line) for line in fh if line.strip()]
    pairs = meta["pairs"]
    roles = roles or meta["roles"]
    universes = [name for name, _const in UNIVERSES if name in rows[0]]
    times = np.asarray([r["t"] for r in rows], dtype=float)
    summary: dict = {
        "file": str(path),
        "samples": len(rows),
        "duration_s": round(float(times[-1] - times[0]), 2) if len(times) else 0.0,
        "roles": {},
    }
    device_to_role = {}
    for role in roles:
        for kind in ("source", "proxy"):
            index = pairs[role][kind]
            if index is not None:
                device_to_role[index] = f"{role}:{kind}"

    for universe in universes:
        arrays = {}
        for index in device_to_role:
            vals = np.asarray([r[universe][str(index)] for r in rows], dtype=float)
            # Make quaternion signs continuous so interpolation is meaningful.
            q = vals[:, 3:7].copy()
            for i in range(1, len(q)):
                if np.dot(q[i], q[i - 1]) < 0.0:
                    q[i] = -q[i]
            arrays[index] = {
                "pos": vals[:, 0:3],
                "quat": q,
                "linvel_field": vals[:, 7:10],
                "angvel_field": vals[:, 10:13],
                "valid": vals[:, 13],
            }

        for role in roles:
            src = pairs[role]["source"]
            prx = pairs[role]["proxy"]
            if src is None or prx is None or src not in arrays or prx not in arrays:
                continue
            a, b = arrays[src], arrays[prx]
            result = summary["roles"].setdefault(role, {})
            u = result.setdefault(universe, {})
            u["source"] = {
                "updates": _change_rate(times, a["pos"], a["quat"]),
                "linear_velocity_field_max": round(float(np.linalg.norm(a["linvel_field"], axis=1).max()), 4),
                "angular_velocity_field_max": round(float(np.linalg.norm(a["angvel_field"], axis=1).max()), 4),
                "valid_samples": int(a["valid"].sum()),
            }
            u["proxy"] = {
                "updates": _change_rate(times, b["pos"], b["quat"]),
                "linear_velocity_field_max": round(float(np.linalg.norm(b["linvel_field"], axis=1).max()), 4),
                "angular_velocity_field_max": round(float(np.linalg.norm(b["angvel_field"], axis=1).max()), 4),
                "valid_samples": int(b["valid"].sum()),
            }
            # Constant position offsets are expected; remove the mean before
            # comparing motion.  Quaternion components are compared directly
            # (CHEST/WAIST custom rotations are zero in the normal profile).
            u["position"] = _best_lag(times, a["pos"], b["pos"])
            u["orientation"] = _best_lag(times, a["quat"][:, :3], b["quat"][:, :3])
            # A cheaper and very robust check for human shake tests: compare
            # motion energy envelopes (speed / angular speed) rather than pose.
            pos_speed = np.gradient(a["pos"], times, axis=0)
            pos_speed_p = np.gradient(b["pos"], times, axis=0)
            ang_a = np.gradient(a["quat"][:, :3], times, axis=0)
            ang_b = np.gradient(b["quat"][:, :3], times, axis=0)
            u["motion_energy"] = _best_lag(
                times,
                np.column_stack([
                    np.linalg.norm(pos_speed, axis=1),
                    np.linalg.norm(ang_a, axis=1),
                ]),
                np.column_stack([
                    np.linalg.norm(pos_speed_p, axis=1),
                    np.linalg.norm(ang_b, axis=1),
                ]),
            )
    return summary


def print_summary(summary: dict) -> None:
    print(f"\n=== {summary['file']} ===")
    print(f"samples={summary['samples']} duration={summary['duration_s']}s")
    for role, data in summary["roles"].items():
        for universe, u in data.items():
            print(f"\n{role} [{universe}]")
            for kind in ("source", "proxy"):
                info = u[kind]
                upd = info["updates"]
                print(
                    f"  {kind:6s}: updates={upd.get('updates')} "
                    f"rate={upd.get('update_hz')}Hz interval={upd.get('median_interval_ms')}ms "
                    f"v_field_max={info['linear_velocity_field_max']} "
                    f"w_field_max={info['angular_velocity_field_max']} "
                    f"valid={info['valid_samples']}"
                )
            for key in ("position", "orientation", "motion_energy"):
                est = u.get(key)
                if est:
                    print(
                        f"  {key:13s}: lag={est['lag_ms']:+.1f} ms  "
                        f"corr={est['correlation']:.3f}  (positive = proxy lags)"
                    )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=float, default=30.0)
    parser.add_argument("--hz", type=float, default=240.0)
    parser.add_argument("--roles", nargs="+", default=["WAIST", "CHEST"])
    parser.add_argument("--universes", nargs="+", default=["raw", "standing"])
    parser.add_argument("--output", default="")
    parser.add_argument("--analyze", default="", help="analyze an existing JSONL capture")
    args = parser.parse_args(argv)

    if args.analyze:
        path = Path(args.analyze)
        summary = analyze(path)
    else:
        if not args.output:
            stamp = time.strftime("%Y%m%d_%H%M%S")
            args.output = str(Path("captures") / f"pose_latency_{stamp}.jsonl")
        path = capture(args)
        summary = analyze(path)
    print_summary(summary)
    summary_path = path.with_suffix(".summary.json")
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nsummary: {summary_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
