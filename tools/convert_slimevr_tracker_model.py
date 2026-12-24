#!/usr/bin/env python3
"""Convert SlimeVR's tracker.gltf into the OBJ/MTL/PNG form SteamVR loads.

The source model is stored unmodified in third_party/slimevr/tracker.gltf
(SlimeVR, MIT/Apache-2.0).  SteamVR render models use metres, while the glTF
model is authored in 0.1 m units.  SlimeVR's GUI also rotates it +90 degrees
around X before displaying it with a tracker quaternion, and SteamVR needs an
additional 180 degrees around Y to face forward.

The glTF material has no texture image, only a purple base colour.  SteamVR
renders single-colour OBJ materials as flat, so the converter bakes a soft
three-light studio shading pass into a PNG: normals are rasterised in UV space
and the resulting texture gives the tracker readable highlights, side shading
and dark undersides without needing runtime texture lights.
"""
from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path

import numpy as np
from PIL import Image


MODEL_SCALE_TO_METRES = 0.1
TEXTURE_SIZE = 1024


def linear_to_srgb(value: float) -> float:
    value = max(0.0, min(1.0, value))
    return 12.92 * value if value <= 0.0031308 else 1.055 * (value ** (1.0 / 2.4)) - 0.055


def linear_to_srgb_array(values: np.ndarray) -> np.ndarray:
    values = np.clip(values, 0.0, 1.0)
    return np.where(values <= 0.0031308, values * 12.92, 1.055 * np.power(values, 1.0 / 2.4) - 0.055)


def normalized(vector: np.ndarray) -> np.ndarray:
    return vector / np.linalg.norm(vector)


def bake_studio_texture(
    uv_gltf: np.ndarray,
    normals: np.ndarray,
    indices: np.ndarray,
    base_linear: np.ndarray,
    size: int = TEXTURE_SIZE,
) -> Image.Image:
    """Bake studio-style lighting into a texture using the mesh's UVs/normals."""
    # Soft three-light rig in the final SteamVR model space (+Y up).  A fixed
    # view direction gives a broad matte-plastic highlight on the key light.
    key = normalized(np.array([-0.35, 0.75, 0.55]))
    fill = normalized(np.array([0.60, 0.15, 0.75]))
    rim = normalized(np.array([0.25, -0.25, -0.90]))
    view = normalized(np.array([0.05, 0.35, 1.0]))
    key_half = normalized(key + view)
    fill_half = normalized(fill + view)

    def shade(normal: np.ndarray) -> np.ndarray:
        length = np.linalg.norm(normal, axis=-1, keepdims=True)
        normal = normal / np.maximum(length, 1e-9)
        key_ndl = np.clip(normal @ key, 0.0, None)
        fill_ndl = np.clip(normal @ fill, 0.0, None)
        rim_ndl = np.clip(normal @ rim, 0.0, None)
        diffuse = 0.20 + 0.70 * key_ndl + 0.16 * fill_ndl + 0.10 * rim_ndl
        spec = (
            0.30 * np.power(np.clip(normal @ key_half, 0.0, None), 36.0)
            + 0.10 * np.power(np.clip(normal @ fill_half, 0.0, None), 40.0)
        )
        return base_linear[None, :] * diffuse[:, None] + spec[:, None]

    linear = np.zeros((size, size, 3), dtype=np.float64)
    covered = np.zeros((size, size), dtype=bool)
    triangles = indices.reshape(-1, 3)
    for tri in triangles:
        tri_uv = uv_gltf[tri]
        tri_normals = normals[tri]
        # glTF image rows run top-to-bottom.  The OBJ writer flips V to the
        # bottom-left convention, so rasterise here with the original V.
        x = tri_uv[:, 0] * size
        y = tri_uv[:, 1] * size
        xmin = max(0, int(np.floor(x.min() - 1)))
        xmax = min(size, int(np.ceil(x.max() + 1)))
        ymin = max(0, int(np.floor(y.min() - 1)))
        ymax = min(size, int(np.ceil(y.max() + 1)))
        if xmin >= xmax or ymin >= ymax:
            continue
        xs = np.arange(xmin, xmax, dtype=np.float64) + 0.5
        ys = np.arange(ymin, ymax, dtype=np.float64) + 0.5
        gx, gy = np.meshgrid(xs, ys)
        denom = (y[1] - y[2]) * (x[0] - x[2]) + (x[2] - x[1]) * (y[0] - y[2])
        if abs(denom) < 1e-12:
            continue
        w0 = ((y[1] - y[2]) * (gx - x[2]) + (x[2] - x[1]) * (gy - y[2])) / denom
        w1 = ((y[2] - y[0]) * (gx - x[2]) + (x[0] - x[2]) * (gy - y[2])) / denom
        w2 = 1.0 - w0 - w1
        inside = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6)
        if not inside.any():
            continue
        interpolated = (
            w0[..., None] * tri_normals[0]
            + w1[..., None] * tri_normals[1]
            + w2[..., None] * tri_normals[2]
        )
        colors = shade(interpolated.reshape(-1, 3)).reshape(inside.shape + (3,))
        view_tile = linear[ymin:ymax, xmin:xmax]
        view_tile[inside] = colors[inside]
        covered[ymin:ymax, xmin:xmax] |= inside

    # Bleed island colours into the texels outside the UV islands so bilinear
    # filtering at seams does not pull in a background colour.
    known = covered.copy()
    for _ in range(24):
        padded = np.pad(linear, ((1, 1), (1, 1), (0, 0)), mode="edge")
        padded_known = np.pad(known.astype(np.float64), 1, mode="constant")
        accum = np.zeros_like(linear)
        count = np.zeros((size, size), dtype=np.float64)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dx == 0 and dy == 0:
                    continue
                neighbor = padded[1 + dy : 1 + dy + size, 1 + dx : 1 + dx + size]
                neighbor_known = padded_known[1 + dy : 1 + dy + size, 1 + dx : 1 + dx + size]
                accum += neighbor * neighbor_known[..., None]
                count += neighbor_known
        fillable = (~known) & (count > 0.0)
        if not fillable.any():
            break
        linear[fillable] = accum[fillable] / count[fillable][:, None]
        known |= fillable

    if not known.all():
        fallback = linear[known].mean(axis=0)
        linear[~known] = fallback

    srgb = np.clip(linear_to_srgb_array(linear), 0.0, 1.0)
    rgba = np.empty((size, size, 4), dtype=np.uint8)
    rgba[..., :3] = np.round(srgb * 255.0).astype(np.uint8)
    rgba[..., 3] = 255
    return Image.fromarray(rgba, "RGBA")


def read_accessor(doc: dict, raw: bytes, accessor_index: int, dtype, components: int) -> np.ndarray:
    accessor = doc["accessors"][accessor_index]
    view = doc["bufferViews"][accessor["bufferView"]]
    start = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
    count = accessor["count"]
    stride = view.get("byteStride")
    item_size = np.dtype(dtype).itemsize * components
    if not stride or stride == item_size:
        return np.frombuffer(raw, dtype=dtype, count=count * components, offset=start).reshape(count, components)
    out = np.empty((count, components), dtype=dtype)
    for i in range(count):
        offset = start + i * stride
        out[i] = np.frombuffer(raw, dtype=dtype, count=components, offset=offset)
    return out


def main(argv=None) -> int:
    root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default=str(root / "third_party" / "slimevr" / "tracker.gltf"))
    parser.add_argument(
        "--output",
        default=str(root / "driver" / "slimevr_takeover" / "resources" / "rendermodels" / "slimevr_tracker"),
    )
    parser.add_argument("--name", default="slimevr_tracker")
    args = parser.parse_args(argv)

    source = Path(args.input)
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    doc = json.loads(source.read_text(encoding="utf-8"))

    buffer_uri = doc["buffers"][0]["uri"]
    if not buffer_uri.startswith("data:"):
        raise ValueError("Only embedded glTF buffers are supported")
    raw = base64.b64decode(buffer_uri.split(",", 1)[1])

    primitive = doc["meshes"][0]["primitives"][0]
    attributes = primitive["attributes"]
    positions = read_accessor(doc, raw, attributes["POSITION"], "<f4", 3).astype(np.float64)
    normals = read_accessor(doc, raw, attributes["NORMAL"], "<f4", 3).astype(np.float64)
    texcoords = read_accessor(doc, raw, attributes["TEXCOORD_0"], "<f4", 2).astype(np.float64)
    index_dtype = "<u2" if doc["accessors"][primitive["indices"]]["componentType"] == 5123 else "<u4"
    indices = read_accessor(doc, raw, primitive["indices"], index_dtype, 1).reshape(-1).astype(np.int64)

    # Same local orientation as the SlimeVR GUI: modelGroup.rotation.x = PI/2.
    # Right-handed +90 degrees around X: (x, y, z) -> (x, -z, y).
    # SteamVR showed that orientation facing backwards on the real trackers,
    # so add 180 degrees around the vertical (Y) axis: (x, y, z) -> (-x, y, -z).
    positions = np.column_stack([-positions[:, 0], -positions[:, 2], -positions[:, 1]]) * MODEL_SCALE_TO_METRES
    normals = np.column_stack([-normals[:, 0], -normals[:, 2], -normals[:, 1]])
    lengths = np.linalg.norm(normals, axis=1, keepdims=True)
    normals = normals / np.where(lengths > 1e-9, lengths, 1.0)
    uv_gltf = texcoords.copy()
    # glTF UV origin is top-left, OBJ normally bottom-left.
    texcoords = np.column_stack([uv_gltf[:, 0], 1.0 - uv_gltf[:, 1]])

    material = doc["materials"][primitive.get("material", 0)]
    pbr = material.get("pbrMetallicRoughness", {})
    base = pbr.get("baseColorFactor", [1.0, 1.0, 1.0, 1.0])
    srgb = [linear_to_srgb(float(channel)) for channel in base[:3]]
    base_linear = np.array([float(channel) for channel in base[:3]], dtype=np.float64)
    texture_name = f"{args.name}.png"
    texture = bake_studio_texture(uv_gltf, normals, indices, base_linear)
    texture.save(output / texture_name)

    mtl_name = f"{args.name}.mtl"
    mtl = [
        f"# Converted from third_party/slimevr/tracker.gltf (SlimeVR, MIT/Apache-2.0).",
        f"newmtl {material.get('name', 'Case').replace(' ', '_')}",
        "Ka 0.000000 0.000000 0.000000",
        f"Kd {srgb[0]:.6f} {srgb[1]:.6f} {srgb[2]:.6f}",
        "Ks 0.080000 0.080000 0.080000",
        "Ns 36.000000",
        "d 1.000000",
        "illum 2",
        f"map_Kd {texture_name}",
        "",
    ]
    (output / mtl_name).write_text("\n".join(mtl), encoding="utf-8")

    obj_name = f"{args.name}.obj"
    lines = [
        "# Converted from third_party/slimevr/tracker.gltf (SlimeVR, MIT/Apache-2.0).",
        "# Scale: 0.1 m per glTF unit; +90 deg X (SlimeVR GUI) then 180 deg Y (SteamVR-facing).",
        f"mtllib {mtl_name}",
        "g default",
        "s off",
    ]
    lines += [f"v {x:.6f} {y:.6f} {z:.6f}" for x, y, z in positions]
    lines += [f"vt {u:.6f} {v:.6f}" for u, v in texcoords]
    lines += [f"vn {x:.6f} {y:.6f} {z:.6f}" for x, y, z in normals]
    for tri in indices.reshape(-1, 3):
        a, b, c = (int(i) + 1 for i in tri)
        lines.append(f"f {a}/{a}/{a} {b}/{b}/{b} {c}/{c}/{c}")
    lines.append("")
    (output / obj_name).write_text("\n".join(lines), encoding="utf-8")

    description = {
        "components": {
            "body": {
                "filename": obj_name,
                "component_local": {
                    "origin": [0.0, 0.0, 0.0],
                    "rotate_xyz": [0.0, 0.0, 0.0],
                },
            }
        }
    }
    (output / f"{args.name}.json").write_text(json.dumps(description, indent=4) + "\n", encoding="utf-8")

    print(f"Source: {source}")
    print(f"Vertices: {len(positions)}, triangles: {len(indices) // 3}")
    print(
        "Bounds (m):",
        np.round(positions.min(axis=0), 4).tolist(),
        "..",
        np.round(positions.max(axis=0), 4).tolist(),
    )
    print(f"Output: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
