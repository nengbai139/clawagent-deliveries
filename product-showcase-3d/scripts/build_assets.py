#!/usr/bin/env python3
"""Deterministic builder for the self-made assets of product-showcase-3d.

Outputs (all fictional, self-authored, CC0-1.0):
  assets/product.glb                 single mesh "AuraMini", two material slots: body / accent
  assets/textures/ceramic.png        256x256 diffuse map (matte ceramic)
  assets/textures/brushed-metal.png  256x256 diffuse map (brushed aluminium)
  assets/textures/terrazzo.png       256x256 diffuse map (terrazzo chips)
  assets/reference.png               960x540 design reference illustration

Pure standard library (struct / zlib / json / math / random), fixed seeds, so
running this script twice in the same environment produces byte-identical files
(and identical decoded pixels across zlib versions).

Usage:
  python3 scripts/build_assets.py            # writes ./assets next to the package
  python3 scripts/build_assets.py --out DIR  # writes DIR/product.glb, DIR/textures/...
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

# ---------------------------------------------------------------------------
# PNG writer (RGB8, filter 0, zlib level 9)
# ---------------------------------------------------------------------------

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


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


def _clamp_byte(v: float) -> int:
    if v < 0:
        return 0
    if v > 255:
        return 255
    return int(v + 0.5)


# ---------------------------------------------------------------------------
# Procedural textures (256x256, deterministic seeds)
# ---------------------------------------------------------------------------


def build_ceramic(size: int = 256) -> bytearray:
    rng = random.Random(0xCE4A_0001)
    buf = bytearray(size * size * 3)
    speckles = [
        (rng.randrange(size), rng.randrange(size), rng.uniform(-16, -6))
        for _ in range(180)
    ]
    i = 0
    for y in range(size):
        # gentle vertical glaze gradient
        g = 4.0 * (1.0 - y / (size - 1))
        for x in range(size):
            noise = rng.uniform(-2.5, 2.5)
            base = 242.0 + g + noise
            buf[i] = _clamp_byte(base)
            buf[i + 1] = _clamp_byte(base - 2.0)
            buf[i + 2] = _clamp_byte(base - 8.0)
            i += 3
    for sx, sy, delta in speckles:
        p = (sy * size + sx) * 3
        buf[p] = _clamp_byte(buf[p] + delta)
        buf[p + 1] = _clamp_byte(buf[p + 1] + delta)
        buf[p + 2] = _clamp_byte(buf[p + 2] + delta)
    return buf


def build_brushed_metal(size: int = 256) -> bytearray:
    rng = random.Random(0xB4A5_0002)
    buf = bytearray(size * size * 3)
    row_bias = [rng.uniform(-13, 13) for _ in range(size)]
    # a few brighter / darker hairline bands
    for _ in range(26):
        row = rng.randrange(size)
        row_bias[row] += rng.choice((-1, 1)) * rng.uniform(10, 22)
    i = 0
    for y in range(size):
        bias = row_bias[y]
        for x in range(size):
            streak = 3.0 * math.sin(x * 0.11 + y * 0.37) + rng.uniform(-3.0, 3.0)
            base = 198.0 + bias + streak
            buf[i] = _clamp_byte(base - 4.0)
            buf[i + 1] = _clamp_byte(base)
            buf[i + 2] = _clamp_byte(base + 7.0)
            i += 3
    return buf


def build_terrazzo(size: int = 256) -> bytearray:
    rng = random.Random(0x7E22_0003)
    buf = bytearray(size * size * 3)
    base = (233.0, 227.0, 215.0)
    for i in range(0, size * size * 3, 3):
        n = rng.uniform(-3.0, 3.0)
        buf[i] = _clamp_byte(base[0] + n)
        buf[i + 1] = _clamp_byte(base[1] + n)
        buf[i + 2] = _clamp_byte(base[2] + n)

    palette = [
        (201, 123, 90),   # terracotta
        (126, 146, 118),  # sage
        (60, 64, 72),     # charcoal
        (216, 195, 154),  # sand
        (156, 108, 78),   # umber
    ]
    for _ in range(190):
        cx = rng.uniform(0, size)
        cy = rng.uniform(0, size)
        rx = rng.uniform(4.0, 17.0)
        ry = rx * rng.uniform(0.55, 1.0)
        ang = rng.uniform(0, math.pi)
        ca, sa = math.cos(ang), math.sin(ang)
        color = palette[rng.randrange(len(palette))]
        x0 = max(0, int(cx - rx - 1))
        x1 = min(size - 1, int(cx + rx + 1))
        y0 = max(0, int(cy - ry - 1))
        y1 = min(size - 1, int(cy + ry + 1))
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                dx, dy = x - cx, y - cy
                u = (dx * ca + dy * sa) / rx
                v = (-dx * sa + dy * ca) / ry
                if u * u + v * v <= 1.0:
                    p = (y * size + x) * 3
                    shade = 0.92 + 0.08 * (1.0 - (u * u + v * v))
                    buf[p] = _clamp_byte(color[0] * shade)
                    buf[p + 1] = _clamp_byte(color[1] * shade)
                    buf[p + 2] = _clamp_byte(color[2] * shade)
    return buf


# ---------------------------------------------------------------------------
# Reference illustration (960x540)
# ---------------------------------------------------------------------------

_FONT_5X7 = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "I": ["01110", "00100", "00100", "00100", "00100", "00100", "01110"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "Z": ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "0": ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00001", "01110"],
    " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
}


def _put_px(buf: bytearray, w: int, h: int, x: int, y: int, rgb: tuple[int, int, int], alpha: float = 1.0) -> None:
    if 0 <= x < w and 0 <= y < h:
        p = (y * w + x) * 3
        if alpha >= 1.0:
            buf[p], buf[p + 1], buf[p + 2] = rgb
        else:
            for k in range(3):
                buf[p + k] = _clamp_byte(buf[p + k] * (1.0 - alpha) + rgb[k] * alpha)


def _draw_text(buf: bytearray, w: int, h: int, text: str, x0: int, y0: int, scale: int, rgb) -> None:
    x = x0
    for ch in text:
        glyph = _FONT_5X7.get(ch, _FONT_5X7[" "])
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == "1":
                    for sy in range(scale):
                        for sx in range(scale):
                            _put_px(buf, w, h, x + gx * scale + sx, y0 + gy * scale + sy, rgb)
        x += 6 * scale


def build_reference(width: int = 960, height: int = 540) -> bytearray:
    buf = bytearray(width * height * 3)
    rng = random.Random(0x0379_7004)
    # background: vertical gradient + vignette
    for y in range(height):
        t = y / (height - 1)
        r = 18 + 16 * t
        g = 24 + 20 * t
        b = 32 + 24 * t
        for x in range(width):
            dx = (x - width / 2) / (width / 2)
            dy = (y - height / 2) / (height / 2)
            vig = 1.0 - 0.22 * min(1.0, dx * dx + dy * dy)
            p = (y * width + x) * 3
            buf[p] = _clamp_byte(r * vig)
            buf[p + 1] = _clamp_byte(g * vig)
            buf[p + 2] = _clamp_byte(b * vig)

    cx, cy = width // 2, height // 2 + 20
    body_rx, body_ry_top, body_ry_bot = 132, 26, 34
    top_y, bot_y = cy - 128, cy + 132

    # ground shadow
    for y in range(bot_y - 4, bot_y + 46):
        for x in range(cx - 210, cx + 210):
            u = (x - cx) / 205.0
            v = (y - (bot_y + 20)) / 24.0
            d = u * u + v * v
            if d < 1.0:
                alpha = 0.55 * (1.0 - d) ** 1.4
                _put_px(buf, width, height, x, y, (4, 6, 9), alpha)

    # body silhouette: rounded cylinder with left key light and right falloff
    for y in range(top_y, bot_y + body_ry_bot + 1):
        for x in range(cx - body_rx - 4, cx + body_rx + 5):
            nx = (x - cx) / body_rx
            if abs(nx) > 1.0:
                continue
            # top / bottom elliptical caps
            if y < top_y + body_ry_top and y >= top_y:
                pass
            # silhouette: rounded top ellipse from top_y..top_y+2*ry? simple capsule
            if y < top_y + body_ry_top:
                yy = (top_y + body_ry_top - y) / body_ry_top
                if nx * nx + yy * yy > 1.0:
                    continue
            if y > bot_y - body_ry_bot:
                yy = (y - (bot_y - body_ry_bot)) / body_ry_bot
                if nx * nx + yy * yy > 1.0:
                    continue
            nx = max(-1.0, min(1.0, nx))
            nz = math.sqrt(max(0.0, 1.0 - nx * nx))
            light = max(0.0, -0.55 * nx + 0.75 * nz)
            light = 0.30 + 0.70 * light
            # vertical glaze gradient
            vt = (y - top_y) / max(1.0, bot_y - top_y)
            glaze = 1.0 - 0.10 * vt
            r = 246 * light * glaze
            g = 242 * light * glaze
            b = 232 * light * glaze
            _put_px(buf, width, height, x, y, (_clamp_byte(r), _clamp_byte(g), _clamp_byte(b)))
            # subtle speckle grain
            if rng.random() < 0.02:
                _put_px(buf, width, height, x, y, (214, 208, 196), 0.25)

    # accent top plate (ellipse at top)
    plate_y = top_y - 2
    for y in range(plate_y - 24, plate_y + 20):
        for x in range(cx - 110, cx + 111):
            u = (x - cx) / 108.0
            v = (y - plate_y) / 19.0
            if u * u + v * v <= 1.0:
                shade = 0.82 + 0.18 * math.sqrt(max(0.0, 1.0 - u * u - v * v))
                _put_px(
                    buf, width, height, x, y,
                    (_clamp_byte(186 * shade), _clamp_byte(148 * shade), _clamp_byte(86 * shade)),
                )

    # accent torus ring around the top edge
    ring_cx, ring_cy, ring_rx, ring_ry = cx, top_y - 2, 128, 25
    for y in range(ring_cy - ring_ry - 11, ring_cy + ring_ry + 12):
        for x in range(ring_cx - ring_rx - 11, ring_cx + ring_rx + 12):
            u = (x - ring_cx) / ring_rx
            v = (y - ring_cy) / ring_ry
            d = math.sqrt(u * u + v * v)
            if 0.90 <= d <= 1.06:
                k = 1.0 - abs(d - 0.98) / 0.08
                shade = 0.72 + 0.28 * k
                _put_px(
                    buf, width, height, x, y,
                    (_clamp_byte(205 * shade), _clamp_byte(166 * shade), _clamp_byte(98 * shade)),
                )

    # accent base ring
    base_cy = bot_y + 6
    for y in range(base_cy - 16, base_cy + 18):
        for x in range(cx - 138, cx + 139):
            u = (x - cx) / 132.0
            v = (y - base_cy) / 17.0
            d = math.sqrt(u * u + v * v)
            if 0.90 <= d <= 1.05:
                shade = 0.68 + 0.32 * (1.0 - abs(d - 0.97) / 0.08)
                _put_px(
                    buf, width, height, x, y,
                    (_clamp_byte(176 * shade), _clamp_byte(140 * shade), _clamp_byte(82 * shade)),
                )

    # front status LED on body
    for y in range(cy + 34, cy + 42):
        for x in range(cx - 4, cx + 5):
            if (x - cx) ** 2 + (y - (cy + 38)) ** 2 <= 16:
                _put_px(buf, width, height, x, y, (126, 232, 190))
    for radius in range(9, 24):
        alpha = 0.05 * (1.0 - radius / 24.0)
        for a in range(0, 360, 6):
            x = int(cx + radius * math.cos(math.radians(a)))
            y = int(cy + 38 + radius * math.sin(math.radians(a)))
            _put_px(buf, width, height, x, y, (96, 222, 178), alpha)

    # material swatches (ceramic / brushed metal / terrazzo)
    swatch_y = height - 106
    swatch_colors = [(242, 239, 231), (198, 203, 210), (226, 214, 196)]
    for idx, color in enumerate(swatch_colors):
        sx = width - 330 + idx * 92
        for y in range(swatch_y, swatch_y + 62):
            for x in range(sx, sx + 62):
                if not (0 <= x < width and 0 <= y < height):
                    continue
                # rounded corners via distance from nearest corner
                lx = min(x - sx, sx + 61 - x)
                ly = min(y - swatch_y, swatch_y + 61 - y)
                if lx < 12 and ly < 12 and (12 - lx) ** 2 + (12 - ly) ** 2 > 12 ** 2:
                    continue
                if idx == 1:
                    streak = 10 * math.sin((y - swatch_y) * 0.9) + rng.uniform(-5, 5)
                elif idx == 2:
                    streak = rng.uniform(-26, 22) if rng.random() < 0.13 else rng.uniform(-4, 4)
                else:
                    streak = rng.uniform(-2.5, 2.5)
                _put_px(
                    buf, width, height, x, y,
                    (_clamp_byte(color[0] + streak), _clamp_byte(color[1] + streak), _clamp_byte(color[2] + streak)),
                )

    _draw_text(buf, width, height, "AURA MINI", 64, 64, 4, (238, 234, 224))
    _draw_text(buf, width, height, "REF 03797", 64, 64 + 7 * 4 + 12, 2, (160, 172, 186))
    _draw_text(buf, width, height, "CERAMIC METAL TERRAZZO", width - 330, swatch_y - 24, 2, (170, 182, 196))
    return buf


# ---------------------------------------------------------------------------
# GLB geometry (single mesh, two primitives / material slots)
# ---------------------------------------------------------------------------


class Geometry:
    def __init__(self) -> None:
        self.positions: list[tuple[float, float, float]] = []
        self.normals: list[tuple[float, float, float]] = []
        self.uvs: list[tuple[float, float]] = []
        self.indices: list[int] = []

    def add_vertex(self, p, n, uv) -> int:
        idx = len(self.positions)
        self.positions.append(p)
        self.normals.append(n)
        self.uvs.append(uv)
        return idx

    def add_triangle(self, a: int, b: int, c: int) -> None:
        self.indices.extend((a, b, c))

    def add_quad(self, a: int, b: int, c: int, d: int) -> None:
        self.add_triangle(a, b, c)
        self.add_triangle(a, c, d)


def _normalize(v):
    length = math.sqrt(sum(c * c for c in v))
    if length == 0:
        return (0.0, 1.0, 0.0)
    return tuple(c / length for c in v)


def add_cylinder_body(geo: Geometry, radius=0.80, y0=0.0, y1=0.78, segments=64) -> None:
    # side wall with duplicated seam column for clean UVs
    ring_start = len(geo.positions)
    for i in range(segments + 1):
        a = 2.0 * math.pi * i / segments
        ca, sa = math.cos(a), math.sin(a)
        n = (ca, 0.0, sa)
        geo.add_vertex((radius * ca, y0, radius * sa), n, (i / segments, 0.0))
        geo.add_vertex((radius * ca, y1, radius * sa), n, (i / segments, 1.0))
    for i in range(segments):
        b0 = ring_start + i * 2
        t0 = b0 + 1
        b1 = b0 + 2
        t1 = b0 + 3
        geo.add_triangle(b0, t0, t1)
        geo.add_triangle(b0, t1, b1)

    # top cap (+Y)
    center_top = geo.add_vertex((0.0, y1, 0.0), (0.0, 1.0, 0.0), (0.5, 0.5))
    top_ring = []
    for i in range(segments):
        a = 2.0 * math.pi * i / segments
        ca, sa = math.cos(a), math.sin(a)
        top_ring.append(
            geo.add_vertex(
                (radius * ca, y1, radius * sa),
                (0.0, 1.0, 0.0),
                (0.5 + 0.5 * ca, 0.5 + 0.5 * sa),
            )
        )
    for i in range(segments):
        geo.add_triangle(center_top, top_ring[(i + 1) % segments], top_ring[i])

    # bottom cap (-Y)
    center_bot = geo.add_vertex((0.0, y0, 0.0), (0.0, -1.0, 0.0), (0.5, 0.5))
    bot_ring = []
    for i in range(segments):
        a = 2.0 * math.pi * i / segments
        ca, sa = math.cos(a), math.sin(a)
        bot_ring.append(
            geo.add_vertex(
                (radius * ca, y0, radius * sa),
                (0.0, -1.0, 0.0),
                (0.5 + 0.5 * ca, 0.5 + 0.5 * sa),
            )
        )
    for i in range(segments):
        geo.add_triangle(center_bot, bot_ring[i], bot_ring[(i + 1) % segments])


def add_disc(geo: Geometry, radius: float, y: float, segments: int = 64) -> None:
    center = geo.add_vertex((0.0, y, 0.0), (0.0, 1.0, 0.0), (0.5, 0.5))
    ring = []
    for i in range(segments):
        a = 2.0 * math.pi * i / segments
        ca, sa = math.cos(a), math.sin(a)
        ring.append(
            geo.add_vertex(
                (radius * ca, y, radius * sa),
                (0.0, 1.0, 0.0),
                (0.5 + 0.5 * ca, 0.5 + 0.5 * sa),
            )
        )
    for i in range(segments):
        geo.add_triangle(center, ring[(i + 1) % segments], ring[i])


def add_torus(geo: Geometry, major: float, tube: float, y: float, major_seg: int = 64, tube_seg: int = 12) -> None:
    base = len(geo.positions)
    for i in range(major_seg + 1):
        a = 2.0 * math.pi * i / major_seg
        ca, sa = math.cos(a), math.sin(a)
        for j in range(tube_seg + 1):
            b = 2.0 * math.pi * j / tube_seg
            cb, sb = math.cos(b), math.sin(b)
            rr = major + tube * cb
            n = _normalize((cb * ca, sb, cb * sa))
            geo.add_vertex((rr * ca, y + tube * sb, rr * sa), n, (i / major_seg, j / tube_seg))
    stride = tube_seg + 1
    for i in range(major_seg):
        for j in range(tube_seg):
            p00 = base + i * stride + j
            p10 = base + (i + 1) * stride + j
            p01 = p00 + 1
            p11 = p10 + 1
            geo.add_triangle(p00, p01, p11)
            geo.add_triangle(p00, p11, p10)


def build_glb() -> bytes:
    body = Geometry()
    add_cylinder_body(body)

    accent = Geometry()
    add_disc(accent, radius=0.60, y=0.80)            # top plate
    add_torus(accent, major=0.68, tube=0.050, y=0.80)  # top trim ring
    add_torus(accent, major=0.80, tube=0.035, y=0.035)  # base trim ring

    bin_parts: list[bytes] = []
    buffer_views: list[dict] = []
    accessors: list[dict] = []

    def append_view(raw: bytes, target: int | None = None) -> int:
        # align to 4 bytes
        while len(bin_parts) and sum(len(p) for p in bin_parts) % 4 != 0:
            bin_parts.append(b"\x00")
        offset = sum(len(p) for p in bin_parts)
        bin_parts.append(raw)
        view: dict = {"buffer": 0, "byteOffset": offset, "byteLength": len(raw)}
        if target is not None:
            view["target"] = target
        buffer_views.append(view)
        return len(buffer_views) - 1

    def add_accessor(data: bytes, component_type: int, count: int, acc_type: str,
                     target: int | None, minmax: dict | None = None) -> int:
        view_index = append_view(data, target)
        acc: dict = {
            "bufferView": view_index,
            "componentType": component_type,
            "count": count,
            "type": acc_type,
        }
        if minmax is not None:
            acc["min"] = minmax["min"]
            acc["max"] = minmax["max"]
        accessors.append(acc)
        return len(accessors) - 1

    def add_primitive(geo: Geometry, material_index: int) -> dict:
        pos = b"".join(struct.pack("<3f", *p) for p in geo.positions)
        nrm = b"".join(struct.pack("<3f", *n) for n in geo.normals)
        uv = b"".join(struct.pack("<2f", *t) for t in geo.uvs)
        idx = b"".join(struct.pack("<H", i) for i in geo.indices)
        if len(geo.positions) > 65535:
            raise ValueError("geometry exceeds uint16 index range")
        mins = [min(p[k] for p in geo.positions) for k in range(3)]
        maxs = [max(p[k] for p in geo.positions) for k in range(3)]
        pos_acc = add_accessor(pos, 5126, len(geo.positions), "VEC3", 34962, {"min": mins, "max": maxs})
        nrm_acc = add_accessor(nrm, 5126, len(geo.normals), "VEC3", 34962)
        uv_acc = add_accessor(uv, 5126, len(geo.uvs), "VEC2", 34962)
        idx_acc = add_accessor(idx, 5123, len(geo.indices), "SCALAR", 34963)
        return {
            "attributes": {"POSITION": pos_acc, "NORMAL": nrm_acc, "TEXCOORD_0": uv_acc},
            "indices": idx_acc,
            "material": material_index,
            "mode": 4,
        }

    primitives = [add_primitive(body, 0), add_primitive(accent, 1)]

    # pad total bin to 4 bytes
    while sum(len(p) for p in bin_parts) % 4 != 0:
        bin_parts.append(b"\x00")
    bin_blob = b"".join(bin_parts)

    gltf = {
        "asset": {
            "version": "2.0",
            "generator": "product-showcase-3d/scripts/build_assets.py (self-made, CC0-1.0)",
            "extras": {"product": "AURA Mini", "fictional": True, "license": "CC0-1.0"},
        },
        "scene": 0,
        "scenes": [{"name": "Scene", "nodes": [0]}],
        "nodes": [{"name": "AuraMini", "mesh": 0}],
        "meshes": [
            {
                "name": "AuraMini",
                "primitives": primitives,
                "extras": {"materialSlots": ["body", "accent"]},
            }
        ],
        "materials": [
            {
                "name": "body",
                "pbrMetallicRoughness": {
                    "baseColorFactor": [0.95, 0.94, 0.91, 1.0],
                    "metallicFactor": 0.05,
                    "roughnessFactor": 0.55,
                },
            },
            {
                "name": "accent",
                "pbrMetallicRoughness": {
                    "baseColorFactor": [0.69, 0.55, 0.34, 1.0],
                    "metallicFactor": 0.8,
                    "roughnessFactor": 0.3,
                },
            },
        ],
        "accessors": accessors,
        "bufferViews": buffer_views,
        "buffers": [{"byteLength": len(bin_blob)}],
    }

    json_bytes = json.dumps(gltf, separators=(",", ":"), sort_keys=False).encode("utf-8")
    while len(json_bytes) % 4 != 0:
        json_bytes += b" "

    total = 12 + 8 + len(json_bytes) + 8 + len(bin_blob)
    out = bytearray()
    out += struct.pack("<3I", 0x46546C67, 2, total)
    out += struct.pack("<2I", len(json_bytes), 0x4E4F534A) + json_bytes
    out += struct.pack("<2I", len(bin_blob), 0x004E4942) + bin_blob
    return bytes(out)


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------


def build_all(out_dir: Path) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "textures").mkdir(parents=True, exist_ok=True)

    written: dict[str, Path] = {}
    paths = {
        "product.glb": lambda: build_glb(),
        "textures/ceramic.png": lambda: _png_bytes(256, 256, build_ceramic(256)),
        "textures/brushed-metal.png": lambda: _png_bytes(256, 256, build_brushed_metal(256)),
        "textures/terrazzo.png": lambda: _png_bytes(256, 256, build_terrazzo(256)),
        "reference.png": lambda: _png_bytes(960, 540, build_reference(960, 540)),
    }
    for rel, factory in paths.items():
        target = out_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(factory())
        written[rel] = target
    return written


def _png_bytes(width: int, height: int, rgb: bytearray) -> bytes:
    stride = width * 3
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        raw.extend(rgb[y * stride : (y + 1) * stride])
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        PNG_SIGNATURE
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + _png_chunk(b"IEND", b"")
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the self-made assets for product-showcase-3d")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="output directory (default: ../assets)")
    args = parser.parse_args()
    written = build_all(args.out)
    for rel, path in sorted(written.items()):
        print(f"wrote {rel} ({path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
