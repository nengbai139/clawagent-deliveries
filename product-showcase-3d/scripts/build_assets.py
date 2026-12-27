#!/usr/bin/env python3
"""Deterministic builder for the self-made assets of KERN 01 (#03800).

Outputs (all fictional, self-authored, CC0-1.0):
  assets/model.glb                     glTF 2.0 binary, 9 named nodes, 3 material slots
  assets/textures/ceramic-mist.png     256x256 matte ceramic diffuse map
  assets/textures/walnut-grain.png     256x256 walnut grain diffuse map
  assets/textures/brushed-steel.png    256x256 brushed steel diffuse map
  assets/reference.png                 960x540 design reference illustration

Pure standard library (struct / zlib / json / math / random), fixed seeds.
Running the script twice produces byte-identical files.

Usage:
  python3 scripts/build_assets.py             # writes ./assets next to the package
  python3 scripts/build_assets.py --out DIR   # writes DIR/model.glb, DIR/textures/..., DIR/reference.png
"""
from __future__ import annotations

import argparse
import json
import math
import random
import struct
import zlib
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = PACKAGE_ROOT / "assets"

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


# ---------------------------------------------------------------------------
# PNG writer (RGB8, filter 0, zlib level 9)
# ---------------------------------------------------------------------------


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + tag
        + data
        + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    )


def write_png(path: Path, width: int, height: int, rgb: bytearray) -> None:
    if len(rgb) != width * height * 3:
        raise ValueError("pixel buffer has wrong length")
    stride = width * 3
    raw = bytearray()
    for y in range(height):
        raw.append(0)  # filter type 0 (None)
        raw.extend(rgb[y * stride : (y + 1) * stride])
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    data = (
        PNG_SIGNATURE
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + _png_chunk(b"IEND", b"")
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _byte(v: float) -> int:
    if v < 0:
        return 0
    if v > 255:
        return 255
    return int(v + 0.5)


def _put_px(buf: bytearray, w: int, h: int, x: int, y: int, rgb, alpha: float = 1.0) -> None:
    if 0 <= x < w and 0 <= y < h:
        p = (y * w + x) * 3
        if alpha >= 1.0:
            buf[p], buf[p + 1], buf[p + 2] = int(rgb[0]), int(rgb[1]), int(rgb[2])
        else:
            for k in range(3):
                buf[p + k] = _byte(buf[p + k] * (1.0 - alpha) + rgb[k] * alpha)


# ---------------------------------------------------------------------------
# Procedural textures (256x256, deterministic seeds)
# ---------------------------------------------------------------------------


def build_ceramic_mist(size: int = 256) -> bytearray:
    """Warm off-white matte ceramic with fine mineral speckles."""
    rng = random.Random(0xCE7A_0380)
    buf = bytearray(size * size * 3)
    speckles = [
        (rng.randrange(size), rng.randrange(size), rng.uniform(-18, -7))
        for _ in range(220)
    ]
    i = 0
    for y in range(size):
        band = 5.0 * math.sin(y / size * math.pi * 4.0)
        for x in range(size):
            n = rng.uniform(-2.2, 2.2)
            base = 233.0 + band + n
            buf[i] = _byte(base + 4.0)
            buf[i + 1] = _byte(base)
            buf[i + 2] = _byte(base - 9.0)
            i += 3
    for sx, sy, delta in speckles:
        p = (sy * size + sx) * 3
        for k in range(3):
            buf[p + k] = _byte(buf[p + k] + delta)
    return buf


def build_walnut_grain(size: int = 256) -> bytearray:
    """Warm walnut wood grain with flowing annual rings."""
    rng = random.Random(0x3A1F_0380)
    buf = bytearray(size * size * 3)
    phase = rng.uniform(0, math.tau)
    for y in range(size):
        for x in range(size):
            wave = math.sin(x / size * math.tau * 3.0 + math.sin(y / size * math.tau) * 1.8 + phase)
            rings = 0.5 + 0.5 * math.sin(y * 0.21 + wave * 2.4 + x * 0.03)
            pore = rng.uniform(-7.0, 7.0)
            t = 0.55 + 0.22 * rings
            r = 116.0 + 56.0 * t + pore
            g = 76.0 + 38.0 * t + pore * 0.7
            b = 46.0 + 24.0 * t + pore * 0.5
            p = (y * size + x) * 3
            buf[p] = _byte(r)
            buf[p + 1] = _byte(g)
            buf[p + 2] = _byte(b)
    # two darker knot streaks, deterministic
    for k in range(3):
        ky = rng.randrange(size)
        kx = rng.randrange(size)
        for dy in range(-3, 4):
            for dx in range(-20, 21):
                p = (((ky + dy) % size) * size + ((kx + dx) % size)) * 3
                for c in range(3):
                    buf[p + c] = _byte(buf[p + c] * 0.82)
    return buf


def build_brushed_steel(size: int = 256) -> bytearray:
    """Cool brushed stainless steel with horizontal hairline streaks."""
    rng = random.Random(0x57EE_0380)
    buf = bytearray(size * size * 3)
    row_bias = [rng.uniform(-15, 15) for _ in range(size)]
    for _ in range(22):
        row = rng.randrange(size)
        row_bias[row] += rng.choice((-1, 1)) * rng.uniform(9, 21)
    i = 0
    for y in range(size):
        bias = row_bias[y]
        for x in range(size):
            streak = 3.5 * math.sin(x * 0.09 + y * 0.41) + rng.uniform(-2.6, 2.6)
            base = 196.0 + bias + streak
            buf[i] = _byte(base - 2.0)
            buf[i + 1] = _byte(base + 1.0)
            buf[i + 2] = _byte(base + 7.0)
            i += 3
    return buf


def build_textures(out_dir: Path) -> None:
    textures = {
        "ceramic-mist.png": build_ceramic_mist(),
        "walnut-grain.png": build_walnut_grain(),
        "brushed-steel.png": build_brushed_steel(),
    }
    for name, pixels in textures.items():
        write_png(out_dir / "textures" / name, 256, 256, pixels)


# ---------------------------------------------------------------------------
# GLB geometry builders (local coordinates per node, Y up)
# ---------------------------------------------------------------------------


def _normalize(v):
    x, y, z = v
    n = math.sqrt(x * x + y * y + z * z)
    if n == 0:
        return (0.0, 1.0, 0.0)
    return (x / n, y / n, z / n)


def _rot_x(v, angle: float):
    c, s = math.cos(angle), math.sin(angle)
    x, y, z = v
    return (x, y * c - z * s, y * s + z * c)


def _rot_y(v, angle: float):
    c, s = math.cos(angle), math.sin(angle)
    x, y, z = v
    return (x * c + z * s, y, -x * s + z * c)


class MeshBuilder:
    def __init__(self) -> None:
        self.positions: list[tuple[float, float, float]] = []
        self.normals: list[tuple[float, float, float]] = []
        self.uvs: list[tuple[float, float]] = []
        self.indices: list[int] = []

    def _vertex(self, pos, normal, uv) -> int:
        self.positions.append(pos)
        self.normals.append(normal)
        self.uvs.append(uv)
        return len(self.positions) - 1

    def add_cylinder(
        self,
        radius_top: float,
        radius_bottom: float,
        height: float,
        segments: int = 48,
        *,
        transform=None,
        uv_repeat: float = 1.0,
    ) -> None:
        """Cylinder/frustum centred at origin with axis +Y, optional vertex transform."""
        if transform is None:
            def transform(p):
                return p
        half = height / 2.0
        slope = (radius_bottom - radius_top) / height

        top_ring = []
        bot_ring = []
        for i in range(segments + 1):
            theta = math.tau * i / segments
            ct, st = math.cos(theta), math.sin(theta)
            normal = _normalize((height * ct, radius_bottom - radius_top, height * st))
            u = (i / segments) * uv_repeat
            top_ring.append(
                self._vertex(transform((radius_top * ct, half, radius_top * st)), transform(normal), (u, uv_repeat))
            )
            bot_ring.append(
                self._vertex(transform((radius_bottom * ct, -half, radius_bottom * st)), transform(normal), (u, 0.0))
            )
        for i in range(segments):
            a, b = top_ring[i], top_ring[i + 1]
            c, d = bot_ring[i], bot_ring[i + 1]
            self.indices.extend((a, b, c, b, d, c))

        if radius_top > 0:
            center = self._vertex(transform((0.0, half, 0.0)), transform((0.0, 1.0, 0.0)), (0.5, 0.5))
            ring = []
            for i in range(segments + 1):
                theta = math.tau * i / segments
                ct, st = math.cos(theta), math.sin(theta)
                ring.append(
                    self._vertex(
                        transform((radius_top * ct, half, radius_top * st)),
                        transform((0.0, 1.0, 0.0)),
                        (0.5 + 0.5 * ct, 0.5 + 0.5 * st),
                    )
                )
            for i in range(segments):
                self.indices.extend((center, ring[i + 1], ring[i]))
        if radius_bottom > 0:
            center = self._vertex(transform((0.0, -half, 0.0)), transform((0.0, -1.0, 0.0)), (0.5, 0.5))
            ring = []
            for i in range(segments + 1):
                theta = math.tau * i / segments
                ct, st = math.cos(theta), math.sin(theta)
                ring.append(
                    self._vertex(
                        transform((radius_bottom * ct, -half, radius_bottom * st)),
                        transform((0.0, -1.0, 0.0)),
                        (0.5 + 0.5 * ct, 0.5 + 0.5 * st),
                    )
                )
            for i in range(segments):
                self.indices.extend((center, ring[i], ring[i + 1]))
        _ = slope

    def add_box(self, width: float, height: float, depth: float, offset=(0.0, 0.0, 0.0)) -> None:
        ox, oy, oz = offset
        hx, hy, hz = width / 2.0, height / 2.0, depth / 2.0
        faces = [
            ((1, 0, 0), [(hx, -hy, hz), (hx, -hy, -hz), (hx, hy, -hz), (hx, hy, hz)]),
            ((-1, 0, 0), [(-hx, -hy, -hz), (-hx, -hy, hz), (-hx, hy, hz), (-hx, hy, -hz)]),
            ((0, 1, 0), [(-hx, hy, hz), (hx, hy, hz), (hx, hy, -hz), (-hx, hy, -hz)]),
            ((0, -1, 0), [(-hx, -hy, -hz), (hx, -hy, -hz), (hx, -hy, hz), (-hx, -hy, hz)]),
            ((0, 0, 1), [(-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz)]),
            ((0, 0, -1), [(hx, -hy, -hz), (-hx, -hy, -hz), (-hx, hy, -hz), (hx, hy, -hz)]),
        ]
        for normal, corners in faces:
            base = len(self.positions)
            for pos, uv in zip(corners, [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]):
                self._vertex((pos[0] + ox, pos[1] + oy, pos[2] + oz), normal, uv)
            self.indices.extend((base, base + 1, base + 2, base, base + 2, base + 3))


# ---------------------------------------------------------------------------
# GLB writer (glTF 2.0 binary)
# ---------------------------------------------------------------------------


class GlbBuilder:
    def __init__(self) -> None:
        self.bin = bytearray()
        self.buffer_views: list[dict] = []
        self.accessors: list[dict] = []
        self.meshes: list[dict] = []
        self.nodes: list[dict] = []
        self.materials: list[dict] = []
        self.material_index: dict[str, int] = {}

    def add_material(self, name: str, color, metallic: float, roughness: float) -> int:
        self.materials.append(
            {
                "name": name,
                "pbrMetallicRoughness": {
                    "baseColorFactor": [color[0], color[1], color[2], 1.0],
                    "metallicFactor": metallic,
                    "roughnessFactor": roughness,
                },
            }
        )
        self.material_index[name] = len(self.materials) - 1
        return self.material_index[name]

    def _append_view(self, raw: bytes, target: int | None = None) -> int:
        while len(self.bin) % 4 != 0:
            self.bin.append(0)
        offset = len(self.bin)
        self.bin.extend(raw)
        view = {"buffer": 0, "byteOffset": offset, "byteLength": len(raw)}
        if target is not None:
            view["target"] = target
        self.buffer_views.append(view)
        return len(self.buffer_views) - 1

    def _add_accessor(self, view_index: int, component_type: int, count: int, type_: str, *, min_max=None) -> int:
        accessor = {
            "bufferView": view_index,
            "componentType": component_type,
            "count": count,
            "type": type_,
        }
        if min_max is not None:
            accessor["min"], accessor["max"] = min_max
        self.accessors.append(accessor)
        return len(self.accessors) - 1

    def add_mesh(self, name: str, primitives: list[tuple[MeshBuilder, str]]) -> int:
        gltf_primitives = []
        for builder, material_name in primitives:
            positions_raw = b"".join(struct.pack("<3f", *p) for p in builder.positions)
            normals_raw = b"".join(struct.pack("<3f", *n) for n in builder.normals)
            uvs_raw = b"".join(struct.pack("<2f", *uv) for uv in builder.uvs)
            indices_raw = b"".join(struct.pack("<H", i) for i in builder.indices)

            pos_view = self._append_view(positions_raw, 34962)
            norm_view = self._append_view(normals_raw, 34962)
            uv_view = self._append_view(uvs_raw, 34962)
            idx_view = self._append_view(indices_raw, 34963)

            xs = [p[0] for p in builder.positions]
            ys = [p[1] for p in builder.positions]
            zs = [p[2] for p in builder.positions]

            pos_acc = self._add_accessor(
                pos_view,
                5126,
                len(builder.positions),
                "VEC3",
                min_max=([min(xs), min(ys), min(zs)], [max(xs), max(ys), max(zs)]),
            )
            norm_acc = self._add_accessor(norm_view, 5126, len(builder.normals), "VEC3")
            uv_acc = self._add_accessor(uv_view, 5126, len(builder.uvs), "VEC2")
            idx_acc = self._add_accessor(idx_view, 5123, len(builder.indices), "SCALAR")
            gltf_primitives.append(
                {
                    "attributes": {
                        "POSITION": pos_acc,
                        "NORMAL": norm_acc,
                        "TEXCOORD_0": uv_acc,
                    },
                    "indices": idx_acc,
                    "material": self.material_index[material_name],
                }
            )
        self.meshes.append({"name": name, "primitives": gltf_primitives})
        return len(self.meshes) - 1

    def add_node(self, name: str, mesh: int | None, *, translation=None, rotation=None, children=None) -> int:
        node: dict = {"name": name}
        if mesh is not None:
            node["mesh"] = mesh
        if translation is not None:
            node["translation"] = [float(v) for v in translation]
        if rotation is not None:
            node["rotation"] = [float(v) for v in rotation]
        if children:
            node["children"] = list(children)
        self.nodes.append(node)
        return len(self.nodes) - 1

    def to_bytes(self) -> bytes:
        while len(self.bin) % 4 != 0:
            self.bin.append(0)
        gltf = {
            "asset": {
                "version": "2.0",
                "generator": "kern01 build_assets.py",
                "copyright": "CC0-1.0 self-made fictional product KERN 01 (#03800)",
            },
            "scene": 0,
            "scenes": [{"name": "Kern01Scene", "nodes": [0, 1, 2, 3, 4, 5, 6, 7]}],
            "nodes": self.nodes,
            "meshes": self.meshes,
            "materials": self.materials,
            "accessors": self.accessors,
            "bufferViews": self.buffer_views,
            "buffers": [{"byteLength": len(self.bin)}],
        }
        json_raw = json.dumps(gltf, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        while len(json_raw) % 4 != 0:
            json_raw += b" "
        total = 12 + 8 + len(json_raw) + 8 + len(self.bin)
        out = bytearray()
        out.extend(struct.pack("<III", 0x46546C67, 2, total))
        out.extend(struct.pack("<II", len(json_raw), 0x4E4F534A))
        out.extend(json_raw)
        out.extend(struct.pack("<II", len(self.bin), 0x004E4942))
        out.extend(self.bin)
        return bytes(out)


def build_model() -> bytes:
    """KERN 01 hand coffee grinder: 9 nodes, 3 material slots (body/accent/metal)."""
    glb = GlbBuilder()
    glb.add_material("body", (0.86, 0.82, 0.76), 0.04, 0.58)
    glb.add_material("accent", (0.42, 0.28, 0.18), 0.05, 0.62)
    glb.add_material("metal", (0.74, 0.77, 0.80), 0.88, 0.28)

    # Base
    b = MeshBuilder()
    b.add_cylinder(0.52, 0.58, 0.12, 48)
    base_mesh = glb.add_mesh("BaseMesh", [(b, "body")])

    # GripRing (knurled wrap; grooves expressed by chamfered profile)
    b = MeshBuilder()
    b.add_cylinder(0.55, 0.55, 0.38, 48, uv_repeat=2.0)
    grip_mesh = glb.add_mesh("GripRingMesh", [(b, "accent")])

    # Body
    b = MeshBuilder()
    b.add_cylinder(0.50, 0.50, 0.72, 48, uv_repeat=2.0)
    body_mesh = glb.add_mesh("BodyMesh", [(b, "body")])

    # Collar
    b = MeshBuilder()
    b.add_cylinder(0.54, 0.54, 0.10, 48)
    collar_mesh = glb.add_mesh("CollarMesh", [(b, "accent")])

    # Hopper (frustum, wider at the top)
    b = MeshBuilder()
    b.add_cylinder(0.56, 0.46, 0.46, 48, uv_repeat=2.0)
    hopper_mesh = glb.add_mesh("HopperMesh", [(b, "metal")])

    # Lid
    b = MeshBuilder()
    b.add_cylinder(0.58, 0.58, 0.07, 48)
    lid_mesh = glb.add_mesh("LidMesh", [(b, "metal")])

    # Dial: front-facing knurled wheel + indicator notch merged in one mesh
    b = MeshBuilder()
    b.add_cylinder(0.14, 0.14, 0.06, 32, transform=lambda p: _rot_x(p, math.pi / 2.0))
    b.add_box(0.026, 0.075, 0.018, offset=(0.0, 0.06, 0.036))
    dial_mesh = glb.add_mesh("DialMesh", [(b, "metal")])

    # CrankArm: horizontal bar from pivot at +x, rotated 0.65 rad around Y
    b = MeshBuilder()
    b.add_box(0.78, 0.06, 0.10, offset=(0.39, 0.0, 0.0))
    crank_mesh = glb.add_mesh("CrankArmMesh", [(b, "metal")])

    # CrankKnob: child of CrankArm
    b = MeshBuilder()
    b.add_cylinder(0.095, 0.095, 0.24, 32)
    knob_mesh = glb.add_mesh("CrankKnobMesh", [(b, "accent")])

    crank_angle = 0.65
    glb.add_node("Base", base_mesh, translation=(0.0, 0.06, 0.0))
    glb.add_node("GripRing", grip_mesh, translation=(0.0, 0.31, 0.0))
    glb.add_node("Body", body_mesh, translation=(0.0, 0.86, 0.0))
    glb.add_node("Collar", collar_mesh, translation=(0.0, 1.27, 0.0))
    glb.add_node("Hopper", hopper_mesh, translation=(0.0, 1.55, 0.0))
    glb.add_node("Lid", lid_mesh, translation=(0.0, 1.82, 0.0))
    glb.add_node("Dial", dial_mesh, translation=(0.0, 0.27, 0.56))
    glb.add_node(
        "CrankArm",
        crank_mesh,
        translation=(0.0, 1.93, 0.0),
        rotation=(0.0, math.sin(crank_angle / 2.0), 0.0, math.cos(crank_angle / 2.0)),
        children=[8],
    )
    glb.add_node("CrankKnob", knob_mesh, translation=(0.78, 0.12, 0.0))
    return glb.to_bytes()


# ---------------------------------------------------------------------------
# Reference illustration (960x540)
# ---------------------------------------------------------------------------

_FONT_5X7 = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "G": ["01110", "10001", "10000", "10111", "10001", "10001", "01110"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["01110", "00100", "00100", "00100", "00100", "00100", "01110"],
    "J": ["00111", "00010", "00010", "00010", "00010", "10010", "01100"],
    "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "Q": ["01110", "10001", "10001", "10001", "10101", "10010", "01101"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "W": ["10001", "10001", "10001", "10101", "10101", "10101", "01010"],
    "X": ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    "Y": ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    "Z": ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    "0": ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00010", "00100", "01000", "11111"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    "6": ["00110", "01000", "10000", "11110", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00010", "01100"],
    "#": ["01010", "01010", "11111", "01010", "11111", "01010", "01010"],
    ".": ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    "-": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    "/": ["00001", "00010", "00010", "00100", "01000", "01000", "10000"],
    ":": ["00000", "01100", "01100", "00000", "01100", "01100", "00000"],
    " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
}


def _draw_text(buf, w, h, text, x0, y0, scale, rgb) -> None:
    x = x0
    for ch in text.upper():
        glyph = _FONT_5X7.get(ch, _FONT_5X7[" "])
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == "1":
                    for sy in range(scale):
                        for sx in range(scale):
                            _put_px(buf, w, h, x + gx * scale + sx, y0 + gy * scale + sy, rgb)
        x += 6 * scale


def _ellipse_fill(buf, w, h, cx, cy, rx, ry, rgb, alpha=1.0) -> None:
    if rx <= 0 or ry <= 0:
        return
    x0 = max(0, int(cx - rx))
    x1 = min(w - 1, int(cx + rx))
    y0 = max(0, int(cy - ry))
    y1 = min(h - 1, int(cy + ry))
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            dx = (x - cx) / rx
            dy = (y - cy) / ry
            if dx * dx + dy * dy <= 1.0:
                _put_px(buf, w, h, x, y, rgb, alpha)


def _draw_cylinder(buf, w, h, cx, y_top, y_bot, rx_top, rx_bot, base_rgb, *, ry=16, seed=0):
    """Shaded cylinder band with elliptical top cap, height y_top..y_bot in pixels."""
    if y_bot <= y_top:
        return
    for y in range(int(y_top), int(y_bot) + 1):
        t = (y - y_top) / max(1.0, (y_bot - y_top))
        rx = rx_top + (rx_bot - rx_top) * t
        x0 = max(0, int(cx - rx))
        x1 = min(w - 1, int(cx + rx))
        for x in range(x0, x1 + 1):
            nx = (x - cx) / rx if rx > 0 else 0.0
            shade = 0.62 + 0.38 * math.cos((nx + 0.35) * 1.35)
            shade *= 0.9 + 0.1 * (1.0 - abs(nx))
            grain = 1.0 + 0.025 * math.sin((x + seed) * 0.21 + y * 0.37)
            rgb = (
                _byte(base_rgb[0] * shade * grain),
                _byte(base_rgb[1] * shade * grain),
                _byte(base_rgb[2] * shade * grain),
            )
            _put_px(buf, w, h, x, y, rgb)
    # top ellipse cap (lighter)
    cap_rgb = (_byte(base_rgb[0] * 1.12), _byte(base_rgb[1] * 1.12), _byte(base_rgb[2] * 1.12))
    _ellipse_fill(buf, w, h, cx, y_top, rx_top, ry, cap_rgb)
    # subtle rim
    inner_rgb = (_byte(base_rgb[0] * 0.82), _byte(base_rgb[1] * 0.82), _byte(base_rgb[2] * 0.82))
    _ellipse_fill(buf, w, h, cx, y_top, rx_top * 0.72, ry * 0.62, inner_rgb)


def _draw_swatch(buf, w, h, x, y, size, rgb, style):
    # rounded-ish square swatch
    r = 14
    for yy in range(y, y + size):
        for xx in range(x, x + size):
            if (xx - x < r and yy - y < r and (xx - x - r) ** 2 + (yy - y - r) ** 2 > r * r) or (
                xx - x >= size - r and yy - y < r and (xx - x - (size - r - 1)) ** 2 + (yy - y - r) ** 2 > r * r
            ) or (
                xx - x < r and yy - y >= size - r and (xx - x - r) ** 2 + (yy - y - (size - r - 1)) ** 2 > r * r
            ) or (
                xx - x >= size - r
                and yy - y >= size - r
                and (xx - x - (size - r - 1)) ** 2 + (yy - y - (size - r - 1)) ** 2 > r * r
            ):
                continue
            u = (xx - x) / size
            v = (yy - y) / size
            if style == "ceramic":
                n = 1.0 + 0.035 * math.sin(u * 31.0) * math.cos(v * 27.0)
                c = (_byte(rgb[0] * n), _byte(rgb[1] * n), _byte(rgb[2] * n))
            elif style == "walnut":
                grain = 0.78 + 0.22 * (0.5 + 0.5 * math.sin(v * 46.0 + math.sin(u * 9.0) * 2.2))
                c = (_byte(rgb[0] * grain), _byte(rgb[1] * grain), _byte(rgb[2] * grain))
            else:
                streak = 0.82 + 0.18 * (0.5 + 0.5 * math.sin(v * 90.0 + u * 3.0))
                c = (_byte(rgb[0] * streak), _byte(rgb[1] * streak), _byte(rgb[2] * streak))
            # soft top-left light
            light = 1.18 - 0.32 * (u + v) / 2.0
            _put_px(buf, w, h, xx, yy, (_byte(c[0] * light), _byte(c[1] * light), _byte(c[2] * light)))


def build_reference(width: int = 960, height: int = 540) -> bytearray:
    buf = bytearray(width * height * 3)
    # warm dark studio backdrop with vignette
    for y in range(height):
        t = y / (height - 1)
        r = 26 + 18 * t
        g = 21 + 14 * t
        b = 17 + 11 * t
        for x in range(width):
            dx = (x - width / 2) / (width / 2)
            dy = (y - height / 2) / (height / 2)
            vig = 1.0 - 0.26 * min(1.0, dx * dx + dy * dy)
            p = (y * width + x) * 3
            buf[p] = _byte(r * vig)
            buf[p + 1] = _byte(g * vig)
            buf[p + 2] = _byte(b * vig)

    # floor shadow
    _ellipse_fill(buf, width, height, 318, 486, 176, 24, (6, 5, 4), alpha=0.55)
    _ellipse_fill(buf, width, height, 318, 484, 118, 15, (4, 3, 3), alpha=0.45)

    # grinder silhouette (world y -> pixel y, 140 px per world unit)
    cx = 318
    ground = 470
    s = 140.0

    def py(world_y: float) -> float:
        return ground - world_y * s

    # Base 0..0.12 body
    _draw_cylinder(buf, width, height, cx, py(0.12), py(0.0), 0.52 * s, 0.58 * s, (214, 204, 188), ry=16, seed=1)
    # GripRing 0.12..0.50 accent
    _draw_cylinder(buf, width, height, cx, py(0.50), py(0.12), 0.55 * s, 0.55 * s, (140, 96, 60), ry=17, seed=2)
    # grooves on grip ring
    for gy in range(int(py(0.50)) + 8, int(py(0.12)) - 4, 7):
        for x in range(cx - 74, cx + 75):
            if abs((x - cx) / 0.55 / s) <= 0.99:
                _put_px(buf, width, height, x, gy, (92, 60, 36), alpha=0.55)
    # Body 0.50..1.22 ceramic
    _draw_cylinder(buf, width, height, cx, py(1.22), py(0.50), 0.50 * s, 0.50 * s, (236, 228, 212), ry=16, seed=3)
    # Collar 1.22..1.32 accent
    _draw_cylinder(buf, width, height, cx, py(1.32), py(1.22), 0.54 * s, 0.54 * s, (140, 96, 60), ry=16, seed=4)
    # Hopper 1.32..1.78 metal (wider at top)
    _draw_cylinder(buf, width, height, cx, py(1.78), py(1.32), 0.56 * s, 0.46 * s, (190, 196, 202), ry=16, seed=5)
    # Lid 1.785..1.855 metal
    _draw_cylinder(buf, width, height, cx, py(1.855), py(1.785), 0.58 * s, 0.58 * s, (205, 211, 217), ry=16, seed=6)
    # crank arm from pivot (cx, py(1.93)) with angle 0.65
    arm_len = 0.78 * s
    ax0, ay0 = cx, py(1.93)
    ax1 = ax0 + arm_len * math.cos(0.65)
    ay1 = ay0 - arm_len * math.sin(0.65) * 0.35
    for step in range(int(arm_len) + 1):
        t = step / arm_len
        px_ = ax0 + (ax1 - ax0) * t
        py_ = ay0 + (ay1 - ay0) * t
        for oy in range(-4, 5):
            for ox in range(-2, 3):
                _put_px(buf, width, height, int(px_ + ox), int(py_ + oy), (182, 188, 194))
    # crank knob
    _draw_cylinder(
        buf, width, height, int(ax1), int(ay1 - 14), int(ay1 + 20),
        0.08 * s, 0.08 * s, (140, 96, 60), ry=8, seed=7,
    )
    # dial knob on the base front (overlay at y 0.27)
    dial_cy = int(py(0.27))
    _ellipse_fill(buf, width, height, cx, dial_cy, 20, 20, (84, 88, 94))
    _ellipse_fill(buf, width, height, cx, dial_cy, 16, 16, (168, 174, 180))
    _ellipse_fill(buf, width, height, cx, dial_cy, 10, 10, (70, 74, 80))
    for k in range(9):
        _put_px(buf, width, height, cx, dial_cy - k, (236, 232, 220))
        _put_px(buf, width, height, cx + 1, dial_cy - k, (236, 232, 220))

    # title block
    _draw_text(buf, width, height, "KERN 01", 56, 42, 5, (244, 238, 226))
    _draw_text(buf, width, height, "HAND COFFEE GRINDER  #03800", 58, 98, 2, (214, 190, 150))
    _draw_text(buf, width, height, "FIELDNOTE SUPPLY / PRODUCT SHOWCASE", 58, 124, 2, (150, 142, 130))

    # right panel: finishes
    panel_x = 632
    _draw_text(buf, width, height, "FINISHES", panel_x, 70, 3, (244, 238, 226))
    swatches = [
        ("ceramic", (239, 231, 216), "CERAMIC / #EFE7D8"),
        ("walnut", (139, 94, 60), "WALNUT / #8B5E3C"),
        ("steel", (201, 206, 211), "STEEL / #C9CED3"),
    ]
    for i, (style, color, label) in enumerate(swatches):
        sy = 126 + i * 112
        _draw_swatch(buf, width, height, panel_x, sy, 72, color, style)
        _draw_text(buf, width, height, label, panel_x + 92, sy + 24, 2, (232, 226, 214))
        _draw_text(buf, width, height, ["BODY + WALNUT ACCENT", "WOOD BODY + CERAMIC ACCENT", "STEEL BODY + CERAMIC ACCENT"][i],
                   panel_x + 92, sy + 44, 1, (156, 148, 136))

    # bottom spec strip
    _draw_text(buf, width, height, "H 217 MM / D 116 MM / ZOOM 0.5-2.0 / GRIND 1-24", 58, 500, 2, (196, 186, 170))
    _draw_text(buf, width, height, "#03800", 812, 500, 2, (214, 190, 150))
    return buf


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def build_all(out_dir: Path) -> None:
    out_dir = Path(out_dir)
    write_png(out_dir / "reference.png", 960, 540, build_reference())
    (out_dir / "model.glb").write_bytes(build_model())
    build_textures(out_dir)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="output assets directory")
    args = parser.parse_args()
    build_all(Path(args.out))
    print(f"wrote assets to {args.out}")


if __name__ == "__main__":
    main()
