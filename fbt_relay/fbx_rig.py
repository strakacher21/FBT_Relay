"""Parse the avatar FBX (binary 7.x) and return its T-pose humanoid bone positions."""
from __future__ import annotations

import math
import struct

FBX_MAGIC = b"Kaydara FBX Binary  \x00\x1a\x00"

ROLE_BONES = {
    "WAIST": "hip",
    "CHEST": "chest",
    "LEFT_FOOT": "foot.L",
    "RIGHT_FOOT": "foot.R",
    "LEFT_KNEE": "shin.L",
    "RIGHT_KNEE": "shin.R",
    "LEFT_ELBOW": "forearm.L",
    "RIGHT_ELBOW": "forearm.R",
}


def _read_node(data: bytes, pos: int, wide: bool):
    if wide:
        end, nprops, plen = struct.unpack_from("<QQQ", data, pos)
        pos += 24
    else:
        end, nprops, plen = struct.unpack_from("<III", data, pos)
        pos += 12
    name_len = data[pos]
    pos += 1
    if end == 0:
        return None, [], pos
    name = data[pos : pos + name_len].decode("latin1")
    pos += name_len
    props_end = pos + plen
    props = []
    for _ in range(nprops):
        t = chr(data[pos])
        pos += 1
        if t == "C":
            props.append(bool(data[pos]))
            pos += 1
        elif t == "Y":
            props.append(struct.unpack_from("<h", data, pos)[0])
            pos += 2
        elif t == "I":
            props.append(struct.unpack_from("<i", data, pos)[0])
            pos += 4
        elif t == "F":
            props.append(struct.unpack_from("<f", data, pos)[0])
            pos += 4
        elif t == "D":
            props.append(struct.unpack_from("<d", data, pos)[0])
            pos += 8
        elif t == "L":
            props.append(struct.unpack_from("<q", data, pos)[0])
            pos += 8
        elif t == "S":
            n = struct.unpack_from("<I", data, pos)[0]
            pos += 4
            props.append(data[pos : pos + n].decode("latin1"))
            pos += n
        elif t == "R":
            n = struct.unpack_from("<I", data, pos)[0]
            pos += 4
            pos += n
            props.append(None)
        elif t in "fdlib":
            n, encoding, comp_len = struct.unpack_from("<III", data, pos)
            pos += 12
            pos += comp_len
            props.append(None)
        else:
            pos = props_end
            break
    pos = props_end
    children = []
    while pos < end:
        node, sub, pos = _read_node(data, pos, wide)
        if node is None:
            break
        children.append((node, sub))
    return name, (props, children), pos


def _euler_xyz(rx, ry, rz):
    x, y, z = map(math.radians, (rx, ry, rz))
    cx, sx = math.cos(x), math.sin(x)
    cy, sy = math.cos(y), math.sin(y)
    cz, sz = math.cos(z), math.sin(z)
    return [
        [cy * cz, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx],
        [cy * sz, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx],
        [-sy, cy * sx, cy * cx],
    ]


def _mat_vec(m, v):
    return [sum(m[i][k] * v[k] for k in range(3)) for i in range(3)]


def _mat_mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def load_bones(path: str) -> dict:
    data = open(path, "rb").read()
    if not data.startswith(FBX_MAGIC):
        raise ValueError("not a binary FBX 7.x file")
    pos = len(FBX_MAGIC)
    version = struct.unpack_from("<I", data, pos)[0]
    pos += 4
    wide = version >= 7500
    top = []
    while pos < len(data) - 32:
        name, node, pos = _read_node(data, pos, wide)
        if name:
            top.append((name, node))

    def find(nodes, want):
        for n, body in nodes:
            if n == want:
                yield body

    models = {}
    for body in find(top, "Objects"):
        props, children = body
        for name, sub in children:
            if name != "Model":
                continue
            sp = sub[0]
            mid = sp[0]
            nm = sp[1].split("\x00")[0] if isinstance(sp[1], str) else "?"
            local = {}
            for n2, b2 in sub[1]:
                if n2 != "Properties70":
                    continue
                for n3, b3 in b2[1]:
                    if n3 != "P":
                        continue
                    p = b3[0]
                    if p[0] in ("Lcl Translation", "Lcl Rotation"):
                        local[p[0]] = [float(v) for v in p[4:7]]
            models[mid] = {"name": nm, "local": local}

    parent = {}
    for body in find(top, "Connections"):
        props, children = body
        for name, sub in children:
            if name != "C":
                continue
            c = sub[0]
            if c[0] == "OO" and c[1] in models and c[2] in models:
                parent[c[1]] = c[2]

    cache = {}

    def world(mid, depth=0):
        if mid in cache:
            return cache[mid]
        m = models.get(mid)
        if not m or depth > 100:
            return [0.0, 0.0, 0.0], [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
        t = m["local"].get("Lcl Translation", [0.0, 0.0, 0.0])
        R = _euler_xyz(*m["local"].get("Lcl Rotation", [0.0, 0.0, 0.0]))
        par = parent.get(mid)
        if par in models:
            pt, pR = world(par, depth + 1)
            pos = [pt[i] + _mat_vec(pR, t)[i] for i in range(3)]
            rot = _mat_mul(pR, R)
        else:
            pos, rot = [float(v) for v in t], R
        cache[mid] = (pos, rot)
        return cache[mid]

    by_name = {v["name"]: k for k, v in models.items()}
    out = {}
    for role, bone in ROLE_BONES.items():
        mid = by_name.get(bone)
        if mid is None:
            continue
        pos, rot = world(mid)
        out[role] = {"pos": pos, "rot": rot}
    eyes = [world(by_name[b])[0] for b in ("eye.L", "eye.R") if b in by_name]
    if eyes:
        out["_EYE"] = [sum(e[i] for e in eyes) / len(eyes) for i in range(3)]
    return out
