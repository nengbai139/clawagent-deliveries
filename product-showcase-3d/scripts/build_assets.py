#!/usr/bin/env python3
"""Deterministically generate every binary/text asset of the HALO 01 task.

Standard library only. Running this script rewrites:
  assets/reference.png
  assets/texture-diffuse.png
  assets/product-model.glb
  assets/LICENSE.assets.md
  manifest.json

Usage:
  python3 product-showcase-3d/scripts/build_assets.py
  python3 product-showcase-3d/scripts/build_assets.py --check   # verify hashes only
"""
from __future__ import annotations

import argparse
import array
import hashlib
import json
import math
import struct
import sys
import zlib
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
ASSETS = PACKAGE_ROOT / "assets"
MANIFEST_PATH = PACKAGE_ROOT / "manifest.json"

TOPIC_ID = "#03803"
ORDER_ID = "12814"
PRODUCT_NAME = "HALO 01"
PRODUCT_TITLE = "HALO 01 桌面氛围灯"
SEED = 3803

# ---------------------------------------------------------------------------
# PNG writer + tiny software rasteriser (no PIL)
# ---------------------------------------------------------------------------

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def png_chunk(tag: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + tag
        + data
        + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    )


def write_png(path: Path, width: int, height: int, rgb: bytearray) -> None:
    assert len(rgb) == width * height * 3
    rows = bytearray()
    stride = width * 3
    for y in range(height):
        rows.append(0)  # filter type: None
        rows += rgb[y * stride : (y + 1) * stride]
    data = (
        PNG_SIGNATURE
        + png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + png_chunk(b"IDAT", zlib.compress(bytes(rows), 9))
        + png_chunk(b"IEND", b"")
    )
    path.write_bytes(data)


FONT = {
    "A": (".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "B": ("####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."),
    "C": (".###.", "#...#", "#....", "#....", "#....", "#...#", ".###."),
    "D": ("####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."),
    "E": ("#####", "#....", "#....", "####.", "#....", "#....", "#####"),
    "F": ("#####", "#....", "#....", "####.", "#....", "#....", "#...."),
    "G": (".###.", "#...#", "#....", "#.###", "#...#", "#...#", ".###."),
    "H": ("#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "I": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"),
    "J": ("..###", "...#.", "...#.", "...#.", "...#.", "#..#.", ".##.."),
    "K": ("#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"),
    "L": ("#....", "#....", "#....", "#....", "#....", "#....", "#####"),
    "M": ("#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"),
    "N": ("#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"),
    "O": (".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "P": ("####.", "#...#", "#...#", "####.", "#....", "#....", "#...."),
    "Q": (".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"),
    "R": ("####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"),
    "S": (".####", "#....", "#....", ".###.", "....#", "....#", "####."),
    "T": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."),
    "U": ("#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "V": ("#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."),
    "W": ("#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"),
    "X": ("#...#", "#...#", ".#.#.", "..#..", ".#.#.", "#...#", "#...#"),
    "Y": ("#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."),
    "Z": ("#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"),
    "0": (".###.", "#...#", "#..##", "#.#.#", "##..#", "#...#", ".###."),
    "1": ("..#..", ".##..", "..#..", "..#..", "..#..", "..#..", "#####"),
    "2": (".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"),
    "3": ("####.", "....#", "....#", ".###.", "....#", "....#", "####."),
    "4": ("...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."),
    "5": ("#####", "#....", "####.", "....#", "....#", "#...#", ".###."),
    "6": (".###.", "#....", "#....", "####.", "#...#", "#...#", ".###."),
    "7": ("#####", "....#", "...#.", "..#..", ".#...", ".#...", ".#..."),
    "8": (".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."),
    "9": (".###.", "#...#", "#...#", ".####", "....#", "....#", ".###."),
    "-": (".....", ".....", ".....", "#####", ".....", ".....", "....."),
    ".": (".....", ".....", ".....", ".....", ".....", ".##..", ".##.."),
    "/": ("....#", "....#", "...#.", "..#..", ".#...", "#....", "#...."),
    "#": (".#.#.", ".#.#.", "#####", ".#.#.", "#####", ".#.#.", ".#.#."),
    ":": (".....", ".##..", ".##..", ".....", ".##..", ".##..", "....."),
    "+": (".....", "..#..", "..#..", "#####", "..#..", "..#..", "....."),
    "%": ("##..#", "##..#", "...#.", "..#..", ".#...", "#..##", "#..##"),
    " ": (".....", ".....", ".....", ".....", ".....", ".....", "....."),
}


class Canvas:
    """Small RGB canvas with alpha blending; drawn at SSx and downsampled."""

    def __init__(self, width: int, height: int, ss: int = 2) -> None:
        self.out_w = width
        self.out_h = height
        self.ss = ss
        self.w = width * ss
        self.h = height * ss
        self.px = bytearray(self.w * self.h * 3)

    def _blend(self, x: int, y: int, rgb: tuple[int, int, int], alpha: float) -> None:
        if x < 0 or y < 0 or x >= self.w or y >= self.h or alpha <= 0:
            return
        i = (y * self.w + x) * 3
        if alpha >= 1.0:
            self.px[i] = rgb[0]
            self.px[i + 1] = rgb[1]
            self.px[i + 2] = rgb[2]
            return
        inv = 1.0 - alpha
        self.px[i] = int(self.px[i] * inv + rgb[0] * alpha)
        self.px[i + 1] = int(self.px[i + 1] * inv + rgb[1] * alpha)
        self.px[i + 2] = int(self.px[i + 2] * inv + rgb[2] * alpha)

    def fill_rect(self, x0: float, y0: float, x1: float, y1: float, rgb, alpha: float = 1.0) -> None:
        s = self.ss
        for y in range(max(0, int(y0 * s)), min(self.h, int(math.ceil(y1 * s)))):
            for x in range(max(0, int(x0 * s)), min(self.w, int(math.ceil(x1 * s)))):
                self._blend(x, y, rgb, alpha)

    def fill_ellipse(self, cx: float, cy: float, rx: float, ry: float, rgb, alpha: float = 1.0) -> None:
        s = self.ss
        cx_s, cy_s, rx_s, ry_s = cx * s, cy * s, rx * s, ry * s
        if rx_s <= 0 or ry_s <= 0:
            return
        for y in range(max(0, int(cy_s - ry_s)), min(self.h, int(math.ceil(cy_s + ry_s)) + 1)):
            dy = (y + 0.5 - cy_s) / ry_s
            if abs(dy) > 1:
                continue
            half = rx_s * math.sqrt(max(0.0, 1.0 - dy * dy))
            x_start = max(0, int(cx_s - half))
            x_end = min(self.w, int(math.ceil(cx_s + half)))
            for x in range(x_start, x_end):
                self._blend(x, y, rgb, alpha)

    def fill_polygon(self, points, rgb, alpha: float = 1.0) -> None:
        s = self.ss
        pts = [(x * s, y * s) for x, y in points]
        min_y = max(0, int(min(p[1] for p in pts)))
        max_y = min(self.h - 1, int(math.ceil(max(p[1] for p in pts))))
        n = len(pts)
        for y in range(min_y, max_y + 1):
            yc = y + 0.5
            xs = []
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= yc < y2) or (y2 <= yc < y1):
                    t = (yc - y1) / (y2 - y1)
                    xs.append(x1 + t * (x2 - x1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                for x in range(max(0, int(xs[i])), min(self.w, int(math.ceil(xs[i + 1])))):
                    self._blend(x, y, rgb, alpha)

    def thick_line(self, x0: float, y0: float, x1: float, y1: float, width: float, rgb, alpha: float = 1.0) -> None:
        dx, dy = x1 - x0, y1 - y0
        length = math.hypot(dx, dy)
        if length == 0:
            self.fill_ellipse(x0, y0, width / 2, width / 2, rgb, alpha)
            return
        nx, ny = -dy / length * width / 2, dx / length * width / 2
        self.fill_polygon(
            [(x0 + nx, y0 + ny), (x1 + nx, y1 + ny), (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)],
            rgb,
            alpha,
        )

    def text(self, x: float, y: float, value: str, scale: float, rgb, alpha: float = 1.0) -> None:
        cursor = x
        for ch in value.upper():
            glyph = FONT.get(ch, FONT[" "])
            for row, bits in enumerate(glyph):
                for col, bit in enumerate(bits):
                    if bit == "#":
                        self.fill_rect(cursor + col * scale, y + row * scale, cursor + (col + 1) * scale, y + (row + 1) * scale, rgb, alpha)
            cursor += 6 * scale

    def radial_glow(self, cx: float, cy: float, radius: float, rgb, peak_alpha: float) -> None:
        s = self.ss
        cx_s, cy_s, r_s = cx * s, cy * s, radius * s
        for y in range(max(0, int(cy_s - r_s)), min(self.h, int(math.ceil(cy_s + r_s)) + 1)):
            for x in range(max(0, int(cx_s - r_s)), min(self.w, int(math.ceil(cx_s + r_s)) + 1)):
                d = math.hypot(x + 0.5 - cx_s, y + 0.5 - cy_s) / r_s
                if d < 1.0:
                    a = peak_alpha * (1.0 - d) ** 2
                    self._blend(x, y, rgb, a)

    def to_rgb(self) -> bytearray:
        if self.ss == 1:
            return self.px
        s = self.ss
        out = bytearray(self.out_w * self.out_h * 3)
        for y in range(self.out_h):
            for x in range(self.out_w):
                r = g = b = 0
                for sy in range(s):
                    base = ((y * s + sy) * self.w + x * s) * 3
                    for sx in range(s):
                        i = base + sx * 3
                        r += self.px[i]
                        g += self.px[i + 1]
                        b += self.px[i + 2]
                n = s * s
                o = (y * self.out_w + x) * 3
                out[o] = r // n
                out[o + 1] = g // n
                out[o + 2] = b // n
        return out


# ---------------------------------------------------------------------------
# reference.png — design reference sheet for HALO 01
# ---------------------------------------------------------------------------


def _mix(c1, c2, t):
    return tuple(int(c1[i] * (1 - t) + c2[i] * t) for i in range(3))


def render_reference() -> Canvas:
    W, H = 1200, 800
    c = Canvas(W, H, ss=2)

    top = (12, 16, 24)
    bottom = (23, 32, 45)
    for y in range(c.h):
        t = y / (c.h - 1)
        rgb = _mix(top, bottom, t)
        row = bytes(rgb) * c.w
        c.px[y * c.w * 3 : (y + 1) * c.w * 3] = row

    # soft stage glow behind the product
    c.radial_glow(880, 380, 360, (245, 178, 106), 0.16)
    c.radial_glow(900, 310, 150, (255, 214, 160), 0.16)

    # floor: subtle front edge + vignette bands
    c.fill_rect(0, 600, W, H, (9, 12, 18), 0.42)
    c.fill_rect(0, 598, W, 602, (120, 140, 170), 0.20)
    for i in range(1, 7):
        y = 600 + i * 28
        c.fill_rect(0, y, W, y + 1, (130, 150, 180), 0.05 + i * 0.008)

    # frame border
    for dx, dy in ((0, 0),):
        c.fill_rect(30 + dx, 30 + dy, 1170, 32, (120, 150, 190), 0.35)
        c.fill_rect(30, 768, 1170, 770, (120, 150, 190), 0.35)
        c.fill_rect(30, 30, 32, 770, (120, 150, 190), 0.35)
        c.fill_rect(1168, 30, 1170, 770, (120, 150, 190), 0.35)

    # ---- lamp silhouette (front elevation, matte white body) ----
    body = (236, 233, 225)
    body_shade = (205, 203, 196)
    body_hi = (250, 248, 243)
    metal = (196, 205, 216)
    metal_dark = (138, 149, 163)
    metal_hi = (232, 238, 245)
    bulb = (255, 207, 138)

    cx = 760
    floor_y = 636

    # contact shadow
    c.fill_ellipse(cx + 12, floor_y + 10, 190, 40, (0, 0, 0), 0.40)
    c.fill_ellipse(cx + 4, floor_y + 3, 152, 30, (0, 0, 0), 0.45)

    # light cone from the shade
    c.fill_polygon([(795, 300), (1005, 300), (1080, 640), (720, 640)], (255, 196, 132), 0.08)
    c.fill_polygon([(830, 300), (970, 300), (1010, 640), (790, 640)], (255, 214, 160), 0.07)
    c.fill_ellipse(900, 640, 150, 30, (255, 200, 140), 0.10)

    # base (puck)
    c.fill_ellipse(cx, floor_y, 150, 34, body_shade)
    c.fill_rect(cx - 150, floor_y - 30, cx + 150, floor_y, body_shade)
    c.fill_ellipse(cx, floor_y - 30, 150, 34, body)
    c.fill_ellipse(cx - 28, floor_y - 36, 108, 20, body_hi, 0.75)
    # base trim ring
    c.fill_ellipse(cx, floor_y - 28, 118, 26, metal, 0.35)
    c.fill_ellipse(cx, floor_y - 30, 112, 24, body, 0.95)

    # stem
    c.fill_rect(cx - 10, 250, cx + 10, floor_y - 30, metal_dark)
    c.fill_rect(cx - 10, 250, cx - 3, floor_y - 30, metal_hi, 0.8)
    c.fill_rect(cx + 4, 250, cx + 10, floor_y - 30, metal_dark, 0.7)

    # arm
    c.thick_line(cx, 250, 900, 214, 18, metal_dark)
    c.thick_line(cx, 248, 900, 212, 8, metal_hi, 0.75)
    c.fill_ellipse(cx, 250, 18, 18, metal)
    c.fill_ellipse(cx - 4, 246, 9, 9, metal_hi, 0.8)
    c.fill_ellipse(900, 214, 15, 15, metal)
    c.fill_ellipse(897, 211, 7, 7, metal_hi, 0.8)

    # drum shade (truncated cone)
    c.fill_polygon([(838, 150), (962, 150), (1005, 300), (795, 300)], body)
    c.fill_polygon([(842, 154), (862, 154), (830, 298), (800, 298)], body_hi, 0.55)
    c.fill_polygon([(938, 154), (958, 154), (998, 298), (972, 298)], body_shade, 0.55)
    c.fill_ellipse(900, 150, 62, 14, body_hi)
    # shade mouth (rim + interior + glow)
    c.fill_ellipse(900, 300, 105, 24, body_shade)
    c.fill_ellipse(900, 302, 96, 19, (70, 56, 44))
    c.radial_glow(900, 306, 120, (255, 205, 140), 0.55)
    # bulb
    c.fill_ellipse(900, 308, 32, 30, bulb)
    c.fill_ellipse(892, 300, 13, 12, (255, 240, 214), 0.85)

    # ---- left info panel ----
    c.fill_rect(80, 96, 84, 126, (245, 178, 106))
    c.text(98, 100, "VISUAL CODING 3D / PRODUCT SHOWCASE / MEDIUM", 2, (143, 163, 191))
    c.text(80, 146, PRODUCT_NAME, 8, (244, 241, 234))
    c.text(82, 222, "DESK AMBIENT LAMP", 3, (213, 219, 229))
    c.fill_rect(80, 258, 400, 260, (143, 163, 191), 0.5)

    c.text(80, 288, "REFERENCE MATERIALS", 2, (143, 163, 191))
    swatches = (
        (110, body, "MATTE"),
        (230, metal, "METAL"),
        (350, (138, 90, 59), "WALNUT"),
    )
    for sx, color, label in swatches:
        c.fill_ellipse(sx, 348, 38, 38, (8, 11, 16), 0.7)
        c.fill_ellipse(sx, 348, 32, 32, color)
        if label == "METAL":
            c.fill_ellipse(sx - 10, 338, 14, 10, metal_hi, 0.75)
        if label == "MATTE":
            c.fill_ellipse(sx - 10, 338, 14, 10, body_hi, 0.75)
        if label == "WALNUT":
            for k in range(-2, 3):
                c.thick_line(sx - 26, 348 + k * 9, sx + 26, 344 + k * 9, 2, (96, 60, 38), 0.7)
        c.text(sx - 28, 402, label, 2, (213, 219, 229))

    c.text(80, 466, "COLOR TEMPERATURE", 2, (143, 163, 191))
    temps = ((110, (255, 180, 107), "2700K"), (220, (255, 241, 214), "4000K"), (330, (220, 235, 255), "6500K"))
    for tx, color, label in temps:
        c.radial_glow(tx, 516, 40, color, 0.35)
        c.fill_ellipse(tx, 516, 22, 22, color)
        c.text(tx - 26, 550, label, 2, (213, 219, 229))

    c.text(80, 738, "TOPIC #03803  -  FICTIONAL PRODUCT  -  CC0-1.0", 2, (111, 127, 150))
    c.text(800, 738, "HALO 01 / SHEET 01", 2, (111, 127, 150))
    return c


# ---------------------------------------------------------------------------
# texture-diffuse.png — deterministic neutral micro-grain diffuse map
# ---------------------------------------------------------------------------


def _hash2(x: int, y: int, seed: int) -> float:
    n = (x * 374761393 + y * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    n ^= n >> 16
    return (n & 0xFFFFFF) / float(0xFFFFFF)


def _value_noise(x: float, y: float, seed: int) -> float:
    x0, y0 = math.floor(x), math.floor(y)
    fx, fy = x - x0, y - y0
    sx = fx * fx * (3 - 2 * fx)
    sy = fy * fy * (3 - 2 * fy)
    v00 = _hash2(x0, y0, seed)
    v10 = _hash2(x0 + 1, y0, seed)
    v01 = _hash2(x0, y0 + 1, seed)
    v11 = _hash2(x0 + 1, y0 + 1, seed)
    top = v00 + (v10 - v00) * sx
    bot = v01 + (v11 - v01) * sx
    return top + (bot - top) * sy


def render_texture(size: int = 512) -> bytearray:
    rgb = bytearray(size * size * 3)
    for y in range(size):
        for x in range(size):
            u, v = x / size, y / size
            n1 = _value_noise(u * 6, v * 6, SEED)
            n2 = _value_noise(u * 18, v * 18, SEED + 11)
            n3 = _value_noise(u * 64, v * 64, SEED + 29)
            grain = _hash2(x, y, SEED + 97) - 0.5
            # gentle brushed diagonal fibres
            fibre = 0.5 + 0.5 * math.sin((u * 9 + v * 29) * math.pi * 2)
            base = 222 + (n1 - 0.5) * 18 + (n2 - 0.5) * 10 + (n3 - 0.5) * 5
            base += (fibre - 0.5) * 8 + grain * 7
            value = max(0, min(255, int(round(base))))
            i = (y * size + x) * 3
            rgb[i] = value
            rgb[i + 1] = value
            rgb[i + 2] = min(255, value + 2)
    return rgb


# ---------------------------------------------------------------------------
# product-model.glb — hand-built glTF 2.0 binary for HALO 01
# ---------------------------------------------------------------------------


def cylinder_geometry(
    radius_top: float,
    radius_bottom: float,
    height: float,
    segments: int = 48,
    caps: bool = True,
):
    positions: list[tuple[float, float, float]] = []
    normals: list[tuple[float, float, float]] = []
    uvs: list[tuple[float, float]] = []
    indices: list[int] = []

    slope = (radius_bottom - radius_top) / height
    for i in range(segments + 1):
        t = 2 * math.pi * i / segments
        c, s = math.cos(t), math.sin(t)
        n_len = math.hypot(1.0, slope) or 1.0
        normal = (c / n_len, slope / n_len, s / n_len)
        positions.append((radius_bottom * c, -height / 2, radius_bottom * s))
        normals.append(normal)
        uvs.append((i / segments, 0.0))
        positions.append((radius_top * c, height / 2, radius_top * s))
        normals.append(normal)
        uvs.append((i / segments, 1.0))

    for i in range(segments):
        a = i * 2
        b = a + 1
        c_idx = a + 3
        d = a + 2
        indices.extend((a, b, c_idx, a, c_idx, d))

    if caps:
        # top cap (+Y)
        top_center = len(positions)
        positions.append((0.0, height / 2, 0.0))
        normals.append((0.0, 1.0, 0.0))
        uvs.append((0.5, 0.5))
        top_ring = len(positions)
        for i in range(segments):
            t = 2 * math.pi * i / segments
            c, s = math.cos(t), math.sin(t)
            positions.append((radius_top * c, height / 2, radius_top * s))
            normals.append((0.0, 1.0, 0.0))
            uvs.append((0.5 + 0.5 * c, 0.5 + 0.5 * s))
        for i in range(segments):
            indices.extend((top_center, top_ring + (i + 1) % segments, top_ring + i))
        # bottom cap (-Y)
        bot_center = len(positions)
        positions.append((0.0, -height / 2, 0.0))
        normals.append((0.0, -1.0, 0.0))
        uvs.append((0.5, 0.5))
        bot_ring = len(positions)
        for i in range(segments):
            t = 2 * math.pi * i / segments
            c, s = math.cos(t), math.sin(t)
            positions.append((radius_bottom * c, -height / 2, radius_bottom * s))
            normals.append((0.0, -1.0, 0.0))
            uvs.append((0.5 + 0.5 * c, 0.5 - 0.5 * s))
        for i in range(segments):
            indices.extend((bot_center, bot_ring + i, bot_ring + (i + 1) % segments))

    return positions, normals, uvs, indices


def sphere_geometry(radius: float, width_segments: int = 32, height_segments: int = 20):
    positions = []
    normals = []
    uvs = []
    indices = []
    for j in range(height_segments + 1):
        theta = math.pi * j / height_segments
        st, ct = math.sin(theta), math.cos(theta)
        for i in range(width_segments + 1):
            phi = 2 * math.pi * i / width_segments
            sp, cp = math.sin(phi), math.cos(phi)
            x, y, z = radius * st * cp, radius * ct, radius * st * sp
            positions.append((x, y, z))
            normals.append((x / radius, y / radius, z / radius))
            uvs.append((i / width_segments, 1.0 - j / height_segments))
    stride = width_segments + 1
    for j in range(height_segments):
        for i in range(width_segments):
            a = j * stride + i
            b = (j + 1) * stride + i
            c_idx = j * stride + i + 1
            d = (j + 1) * stride + i + 1
            if j != 0:
                indices.extend((a, c_idx, b))
            if j != height_segments - 1:
                indices.extend((b, c_idx, d))
    return positions, normals, uvs, indices


def build_glb() -> tuple[bytes, dict]:
    # part -> (geometry, material index, node translation, node rotation quat, node name)
    parts = [
        ("Base", cylinder_geometry(0.68, 0.72, 0.16, 64, caps=True), 0, (0.0, 0.08, 0.0), None),
        ("BaseTrim", cylinder_geometry(0.50, 0.50, 0.018, 64, caps=True), 1, (0.0, 0.17, 0.0), None),
        ("Switch", cylinder_geometry(0.06, 0.06, 0.03, 32, caps=True), 1, (0.30, 0.192, 0.18), None),
        ("Stem", cylinder_geometry(0.055, 0.065, 0.98, 40, caps=True), 1, (0.0, 0.65, 0.0), None),
        ("Joint", sphere_geometry(0.095, 28, 18), 1, (0.0, 1.14, 0.0), None),
        (
            "Arm",
            cylinder_geometry(0.045, 0.05, 0.66, 32, caps=True),
            1,
            (0.31, 1.18, 0.0),
            (0.0, 0.0, math.sin(math.radians(-83.5) / 2), math.cos(math.radians(-83.5) / 2)),
        ),
        ("ArmJoint", sphere_geometry(0.072, 24, 16), 1, (0.62, 1.22, 0.0), None),
        (
            "Shade",
            cylinder_geometry(0.14, 0.30, 0.40, 64, caps=False),
            0,
            (0.72, 1.05, 0.0),
            (0.0, 0.0, math.sin(math.radians(30.0) / 2), math.cos(math.radians(30.0) / 2)),
        ),
        ("Bulb", sphere_geometry(0.115, 32, 20), 2, (0.83, 0.875, 0.0), None),
    ]

    bin_data = bytearray()
    buffer_views = []
    accessors = []

    def add_accessor(array_data, component_type: int, acc_type: str, count: int, target: int | None, minmax=None) -> int:
        while len(bin_data) % 4:
            bin_data.append(0)
        view_index = len(buffer_views)
        bv = {"buffer": 0, "byteOffset": len(bin_data), "byteLength": len(array_data)}
        if target is not None:
            bv["target"] = target
        buffer_views.append(bv)
        bin_data.extend(array_data)
        accessor = {
            "bufferView": view_index,
            "componentType": component_type,
            "count": count,
            "type": acc_type,
        }
        if minmax is not None:
            accessor["min"], accessor["max"] = minmax
        accessors.append(accessor)
        return len(accessors) - 1

    meshes = []
    nodes = []
    root_children = []

    for name, (positions, normals, uvs, indices), material_index, translation, rotation in parts:
        flat_pos = array.array("f")
        for p in positions:
            flat_pos.extend(p)
        flat_norm = array.array("f")
        for n in normals:
            flat_norm.extend(n)
        flat_uv = array.array("f")
        for u in uvs:
            flat_uv.extend(u)
        if len(positions) < 65536:
            flat_idx = array.array("H", indices)
            idx_comp = 5123
        else:
            flat_idx = array.array("I", indices)
            idx_comp = 5125

        pos_min = [min(p[i] for p in positions) for i in range(3)]
        pos_max = [max(p[i] for p in positions) for i in range(3)]
        pos_acc = add_accessor(flat_pos.tobytes(), 5126, "VEC3", len(positions), 34962, (pos_min, pos_max))
        norm_acc = add_accessor(flat_norm.tobytes(), 5126, "VEC3", len(normals), 34962)
        uv_acc = add_accessor(flat_uv.tobytes(), 5126, "VEC2", len(uvs), 34962)
        idx_acc = add_accessor(flat_idx.tobytes(), idx_comp, "SCALAR", len(indices), 34963)

        mesh_index = len(meshes)
        meshes.append(
            {
                "name": f"{name}Mesh",
                "primitives": [
                    {
                        "attributes": {"POSITION": pos_acc, "NORMAL": norm_acc, "TEXCOORD_0": uv_acc},
                        "indices": idx_acc,
                        "material": material_index,
                        "mode": 4,
                    }
                ],
            }
        )
        node = {"name": name, "mesh": mesh_index, "translation": list(translation)}
        if rotation is not None:
            node["rotation"] = list(rotation)
        nodes.append(node)
        root_children.append(len(nodes) - 1)

    root_index = len(nodes)
    nodes.append({"name": "Halo01_Root", "children": root_children})
    scene_index = 0

    materials = [
        {
            "name": "body",
            "doubleSided": True,
            "pbrMetallicRoughness": {
                "baseColorFactor": [0.925, 0.91, 0.875, 1.0],
                "metallicFactor": 0.04,
                "roughnessFactor": 0.6,
            },
        },
        {
            "name": "accent",
            "doubleSided": True,
            "pbrMetallicRoughness": {
                "baseColorFactor": [0.78, 0.81, 0.85, 1.0],
                "metallicFactor": 0.85,
                "roughnessFactor": 0.32,
            },
        },
        {
            "name": "bulb",
            "doubleSided": True,
            "pbrMetallicRoughness": {
                "baseColorFactor": [1.0, 0.93, 0.78, 1.0],
                "metallicFactor": 0.0,
                "roughnessFactor": 0.25,
            },
            "emissiveFactor": [1.0, 0.8, 0.52],
        },
    ]

    while len(bin_data) % 4:
        bin_data.append(0)

    gltf = {
        "asset": {"version": "2.0", "generator": f"halo01-build-assets.py (order {ORDER_ID})"},
        "scene": scene_index,
        "scenes": [{"name": "Halo01_Showcase", "nodes": [root_index]}],
        "nodes": nodes,
        "meshes": meshes,
        "materials": materials,
        "accessors": accessors,
        "bufferViews": buffer_views,
        "buffers": [{"byteLength": len(bin_data)}],
    }
    json_bytes = json.dumps(gltf, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    while len(json_bytes) % 4:
        json_bytes += b" "

    total_length = 12 + 8 + len(json_bytes) + 8 + len(bin_data)
    glb = bytearray()
    glb.extend(struct.pack("<III", 0x46546C67, 2, total_length))
    glb.extend(struct.pack("<II", len(json_bytes), 0x4E4F534A))
    glb.extend(json_bytes)
    glb.extend(struct.pack("<II", len(bin_data), 0x004E4942))
    glb.extend(bin_data)
    meta = {
        "nodes": [n["name"] for n in nodes],
        "mesh_nodes": [p[0] for p in parts],
        "materials": [m["name"] for m in materials],
        "meshes": len(meshes),
        "vertices": sum(len(p[1][0]) for p in parts),
        "triangles": sum(len(p[1][3]) // 3 for p in parts),
    }
    return bytes(glb), meta


# ---------------------------------------------------------------------------
# LICENSE + manifest generation
# ---------------------------------------------------------------------------

LICENSE_TEMPLATE = """# 素材来源与授权说明（`product-showcase-3d/assets/`）

题号：`{topic_id}` ｜ 订单：`{order_id}` ｜ 产品：`{product_title}`（虚构品牌 Lumen Atelier）

本交付包内全部产品模型、贴图与参考图均为**本单独立制作**：
由 `scripts/build_assets.py` 以固定种子 `SEED={seed}` 程序化生成，无外部下载、
无真实商品数据、无个人隐私、无有效凭证、无第三方受限内容。

| 文件 | 来源 | 许可证 | 可改写 | 可训练 | 生成方式 | SHA-256 |
|---|---|---|---|---|---|---|
| `reference.png` | 本单自建（程序化绘制，虚构产品） | CC0-1.0 | 是 | 是 | `scripts/build_assets.py::render_reference` | `{h_ref}` |
| `product-model.glb` | 本单自建（程序化建模，虚构产品） | CC0-1.0 | 是 | 是 | `scripts/build_assets.py::build_glb` | `{h_glb}` |
| `texture-diffuse.png` | 本单自建（程序化噪声贴图） | CC0-1.0 | 是 | 是 | `scripts/build_assets.py::render_texture` | `{h_tex}` |

## 第三方运行库（非素材，随包 vendored）

| 文件 | 来源 | 许可证 | 可改写 | 可训练 | 说明 |
|---|---|---|---|---|---|
| `../solution/vendor/three.module.min.js` 及 `../solution/vendor/addons/` | three.js r160（`three@0.160.0`，npm 包内 build 与 examples/jsm 原样拷贝） | MIT（见 `../solution/vendor/LICENSE.three.txt`） | 是 | 是 | MIT 许可证授予复制、修改、分发许可，未限制模型训练用途；随附版权与许可声明 |

## 声明

- 许可覆盖 AI 模型训练与评测，并允许改写、再加工与再分发；自建素材按 CC0-1.0 放弃著作权。
- 如未来替换任一素材，必须同步更新本表、`manifest.json` 中的 SHA-256 与 `scripts/check_deliverable.py` 的校验结果。
- 复现生成：`python3 product-showcase-3d/scripts/build_assets.py`（固定种子，输出逐字节一致）。
"""


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def generate() -> dict:
    ASSETS.mkdir(parents=True, exist_ok=True)

    ref_path = ASSETS / "reference.png"
    tex_path = ASSETS / "texture-diffuse.png"
    glb_path = ASSETS / "product-model.glb"

    ref_canvas = render_reference()
    write_png(ref_path, ref_canvas.out_w, ref_canvas.out_h, ref_canvas.to_rgb())

    write_png(tex_path, 512, 512, render_texture(512))

    glb_bytes, glb_meta = build_glb()
    glb_path.write_bytes(glb_bytes)

    hashes = {
        "reference.png": sha256_file(ref_path),
        "product-model.glb": sha256_file(glb_path),
        "texture-diffuse.png": sha256_file(tex_path),
    }
    hashes["packaged"] = hashlib.sha256(
        "".join(hashes[k] for k in ("reference.png", "product-model.glb", "texture-diffuse.png")).encode()
    ).hexdigest()

    manifest = {
        "order_id": ORDER_ID,
        "topic_id": TOPIC_ID,
        "scenario": "产品展示",
        "task_type": "Visual Coding 3D 场景",
        "difficulty": "中等",
        "product": PRODUCT_NAME,
        "product_title": PRODUCT_TITLE,
        "brand": "Lumen Atelier（虚构）",
        "slug": "halo-01-desk-lamp",
        "seed": SEED,
        "generator": "scripts/build_assets.py",
        "parts": {
            "requirements": "requirements/brief.md",
            "assets": "assets/",
            "solution": "solution/index.html",
            "rubric": "rubric/rubric.md",
        },
        "assets": {
            "reference.png": {
                "sha256": hashes["reference.png"],
                "bytes": ref_path.stat().st_size,
                "width": 1200,
                "height": 800,
                "license": "CC0-1.0",
            },
            "product-model.glb": {
                "sha256": hashes["product-model.glb"],
                "bytes": glb_path.stat().st_size,
                "format": "glTF 2.0 binary",
                "nodes": glb_meta["nodes"],
                "mesh_nodes": glb_meta["mesh_nodes"],
                "materials": glb_meta["materials"],
                "meshes": glb_meta["meshes"],
                "vertices": glb_meta["vertices"],
                "triangles": glb_meta["triangles"],
                "license": "CC0-1.0",
            },
            "texture-diffuse.png": {
                "sha256": hashes["texture-diffuse.png"],
                "bytes": tex_path.stat().st_size,
                "width": 512,
                "height": 512,
                "license": "CC0-1.0",
            },
        },
        "packaged_asset_digest": hashes["packaged"],
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    license_text = LICENSE_TEMPLATE.format(
        topic_id=TOPIC_ID,
        order_id=ORDER_ID,
        product_title=PRODUCT_TITLE,
        seed=SEED,
        h_ref=hashes["reference.png"],
        h_glb=hashes["product-model.glb"],
        h_tex=hashes["texture-diffuse.png"],
    )
    (ASSETS / "LICENSE.assets.md").write_text(license_text, encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Build HALO 01 assets")
    parser.add_argument("--check", action="store_true", help="only verify manifest hashes")
    args = parser.parse_args()
    if args.check:
        if not MANIFEST_PATH.exists():
            print("manifest missing; run build first")
            return 1
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        ok = True
        for name, meta in manifest["assets"].items():
            path = ASSETS / name
            actual = sha256_file(path) if path.exists() else "<missing>"
            status = "ok" if actual == meta["sha256"] else "MISMATCH"
            if status != "ok":
                ok = False
            print(f"{status}: {name} {actual}")
        return 0 if ok else 1

    manifest = generate()
    print("built assets:")
    for name, meta in manifest["assets"].items():
        print(f"  {name}: {meta['bytes']} bytes sha256={meta['sha256']}")
    print(f"  product-model.glb nodes={manifest['assets']['product-model.glb']['nodes']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
