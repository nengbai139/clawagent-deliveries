#!/usr/bin/env python3
"""Deterministically render assets/reference.png (960x540) using only the Python stdlib.

Usage (from icon-microinteraction/):
    python3 scripts/generate_reference.py
    python3 scripts/generate_reference.py --output assets/reference.png

The image is an original, self-drawn static reference frame for task #02703:
four icon cards (bell / heart / star / send) with their state annotations.
Same input -> byte-identical PNG (no timestamps in PNG chunks).
"""

from __future__ import annotations

import argparse
import math
import struct
import zlib
from pathlib import Path

WIDTH, HEIGHT, SS = 960, 540, 2

# 5x7 bitmap font (rows top->bottom, each row 5 chars).
FONT = {
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    "C": ("01110", "10001", "10000", "10000", "10000", "10001", "01110"),
    "D": ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "F": ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    "G": ("01110", "10001", "10000", "10111", "10001", "10001", "01111"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "I": ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    "J": ("00111", "00010", "00010", "00010", "00010", "10010", "01100"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "P": ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    "Q": ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "U": ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    "V": ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    "W": ("10001", "10001", "10001", "10101", "10101", "10101", "01010"),
    "X": ("10001", "10001", "01010", "00100", "01010", "10001", "10001"),
    "Y": ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    "Z": ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
    "0": ("01110", "10001", "10011", "10101", "11001", "10001", "01110"),
    "1": ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    "2": ("01110", "10001", "00001", "00010", "00100", "01000", "11111"),
    "3": ("11110", "00001", "00001", "01110", "00001", "00001", "11110"),
    "4": ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    "5": ("11111", "10000", "11110", "00001", "00001", "10001", "01110"),
    "6": ("00110", "01000", "10000", "11110", "10001", "10001", "01110"),
    "7": ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    "8": ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    "9": ("01110", "10001", "10001", "01111", "00001", "00010", "01100"),
    ".": ("00000", "00000", "00000", "00000", "00000", "00110", "00110"),
    "/": ("00001", "00001", "00010", "00100", "01000", "10000", "10000"),
    "-": ("00000", "00000", "00000", "11111", "00000", "00000", "00000"),
    "+": ("00000", "00100", "00100", "11111", "00100", "00100", "00000"),
    "#": ("01010", "01010", "11111", "01010", "11111", "01010", "01010"),
    ":": ("00000", "00110", "00110", "00000", "00110", "00110", "00000"),
    " ": ("00000", "00000", "00000", "00000", "00000", "00000", "00000"),
}

BG = (11, 17, 32)
GRID = (17, 27, 48)
SURFACE = (17, 28, 51)
SURFACE_TOP = (25, 39, 68)
BORDER = (36, 50, 77)
TEXT = (226, 232, 240)
MUTED = (148, 163, 184)
ACCENTS = {
    "bell": (56, 189, 248),
    "heart": (251, 113, 133),
    "star": (251, 191, 36),
    "send": (52, 211, 153),
}


class Canvas:
    def __init__(self, width: int, height: int, ss: int = SS) -> None:
        self.fw, self.fh, self.ss = width, height, ss
        self.iw, self.ih = width * ss, height * ss
        self.buf = bytearray(self.iw * self.ih * 3)
        self._fill(BG)

    def _fill(self, color):
        r, g, b = color
        row = bytes((r, g, b)) * self.iw
        for y in range(self.ih):
            self.buf[y * self.iw * 3:(y + 1) * self.iw * 3] = row

    def _px(self, ix: int, iy: int, color) -> None:
        if 0 <= ix < self.iw and 0 <= iy < self.ih:
            i = (iy * self.iw + ix) * 3
            self.buf[i] = color[0]
            self.buf[i + 1] = color[1]
            self.buf[i + 2] = color[2]

    def rounded_rect(self, x, y, w, h, r, color):
        ss = self.ss
        x0, x1 = max(0, int(x * ss)), min(self.iw, int(math.ceil((x + w) * ss)))
        y0, y1 = max(0, int(y * ss)), min(self.ih, int(math.ceil((y + h) * ss)))
        r2 = r * r
        for iy in range(y0, y1):
            fy = (iy + 0.5) / ss
            cy = min(max(fy, y + r), y + h - r)
            dy = fy - cy
            for ix in range(x0, x1):
                fx = (ix + 0.5) / ss
                cx = min(max(fx, x + r), x + w - r)
                dx = fx - cx
                if dx * dx + dy * dy <= r2:
                    self._px(ix, iy, color)

    def line(self, p1, p2, width, color):
        x1, y1 = p1
        x2, y2 = p2
        ss = self.ss
        pad = width / 2 + 1
        x0 = max(0, int((min(x1, x2) - pad) * ss))
        x1i = min(self.iw, int(math.ceil((max(x1, x2) + pad) * ss)))
        y0 = max(0, int((min(y1, y2) - pad) * ss))
        y1i = min(self.ih, int(math.ceil((max(y1, y2) + pad) * ss)))
        vx, vy = x2 - x1, y2 - y1
        l2 = vx * vx + vy * vy
        rad2 = (width / 2) ** 2
        for iy in range(y0, y1i):
            fy = (iy + 0.5) / ss
            for ix in range(x0, x1i):
                fx = (ix + 0.5) / ss
                if l2 == 0:
                    dx, dy = fx - x1, fy - y1
                else:
                    t = ((fx - x1) * vx + (fy - y1) * vy) / l2
                    t = 0.0 if t < 0 else (1.0 if t > 1 else t)
                    dx, dy = fx - (x1 + t * vx), fy - (y1 + t * vy)
                if dx * dx + dy * dy <= rad2:
                    self._px(ix, iy, color)

    def polyline(self, points, width, color, closed=False):
        pts = list(points)
        if closed and pts:
            pts.append(pts[0])
        for a, b in zip(pts, pts[1:]):
            self.line(a, b, width, color)

    def circle(self, cx, cy, r, width, color, fill=False):
        ss = self.ss
        pad = width / 2 + 1 if not fill else 0
        outer = r if fill else r + pad
        x0 = max(0, int((cx - outer) * ss))
        x1 = min(self.iw, int(math.ceil((cx + outer) * ss)))
        y0 = max(0, int((cy - outer) * ss))
        y1 = min(self.ih, int(math.ceil((cy + outer) * ss)))
        for iy in range(y0, y1):
            fy = (iy + 0.5) / ss
            for ix in range(x0, x1):
                fx = (ix + 0.5) / ss
                d = math.hypot(fx - cx, fy - cy)
                if fill:
                    if d <= r:
                        self._px(ix, iy, color)
                elif abs(d - r) <= width / 2:
                    self._px(ix, iy, color)

    def polygon(self, points, color):
        pts = list(points)
        n = len(pts)
        if n < 3:
            return
        ss = self.ss
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        x0 = max(0, int(min(xs) * ss))
        x1 = min(self.iw, int(math.ceil(max(xs) * ss)))
        y0 = max(0, int(min(ys) * ss))
        y1 = min(self.ih, int(math.ceil(max(ys) * ss)))
        for iy in range(y0, y1):
            fy = (iy + 0.5) / ss
            for ix in range(x0, x1):
                fx = (ix + 0.5) / ss
                inside = False
                j = n - 1
                for i in range(n):
                    xi, yi = pts[i]
                    xj, yj = pts[j]
                    if ((yi > fy) != (yj > fy)) and (
                        fx < (xj - xi) * (fy - yi) / (yj - yi + 1e-12) + xi
                    ):
                        inside = not inside
                    j = i
                if inside:
                    self._px(ix, iy, color)

    def text(self, x, y, text, scale, color, align="left"):
        text = text.upper()
        total = (len(text) * 6 - 1) * scale if text else 0
        if align == "center":
            x -= total / 2
        elif align == "right":
            x -= total
        ss = self.ss
        for ci, ch in enumerate(text):
            glyph = FONT.get(ch, FONT[" "])
            gx = x + ci * 6 * scale
            for row, bits in enumerate(glyph):
                for col, bit in enumerate(bits):
                    if bit == "1":
                        fx0 = gx + col * scale
                        fy0 = y + row * scale
                        ix0, ix1 = max(0, int(fx0 * ss)), min(self.iw, int(math.ceil((fx0 + scale) * ss)))
                        iy0, iy1 = max(0, int(fy0 * ss)), min(self.ih, int(math.ceil((fy0 + scale) * ss)))
                        for iy in range(iy0, iy1):
                            for ix in range(ix0, ix1):
                                self._px(ix, iy, color)

    def to_png(self) -> bytes:
        ss = self.ss
        out = bytearray(self.fw * self.fh * 3)
        inv = 1.0 / (ss * ss)
        for y in range(self.fh):
            for x in range(self.fw):
                rr = gg = bb = 0
                for sy in range(ss):
                    base = ((y * ss + sy) * self.iw + x * ss) * 3
                    for sx in range(ss):
                        i = base + sx * 3
                        rr += self.buf[i]
                        gg += self.buf[i + 1]
                        bb += self.buf[i + 2]
                o = (y * self.fw + x) * 3
                out[o] = int(rr * inv + 0.5)
                out[o + 1] = int(gg * inv + 0.5)
                out[o + 2] = int(bb * inv + 0.5)

        raw = bytearray()
        stride = self.fw * 3
        for y in range(self.fh):
            raw.append(0)
            raw.extend(out[y * stride:(y + 1) * stride])

        def chunk(tag: bytes, data: bytes) -> bytes:
            return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

        ihdr = struct.pack(">IIBBBBB", self.fw, self.fh, 8, 2, 0, 0, 0)
        return (
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b"")
        )


def cubic(p0, p1, p2, p3, steps=28):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1 - t
        x = mt**3 * p0[0] + 3 * mt**2 * t * p1[0] + 3 * mt * t**2 * p2[0] + t**3 * p3[0]
        y = mt**3 * p0[1] + 3 * mt**2 * t * p1[1] + 3 * mt * t**2 * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts


def map_pts(points, cx, cy, k):
    return [(cx + (x - 12.0) * k, cy + (y - 12.0) * k) for x, y in points]


def draw_bell(c, cx, cy, k, color, stroke):
    dome = cubic((6, 16), (6, 9.2), (8.2, 5), (12, 5)) + cubic((12, 5), (15.8, 5), (18, 9.2), (18, 16))[1:]
    c.polyline(map_pts(dome, cx, cy, k), stroke, color)
    c.line(*map_pts([(4.5, 16), (19.5, 16)], cx, cy, k), stroke, color)
    clapper = [(9.8, 19.2), (10.4, 20.6), (12, 21.1), (13.6, 20.6), (14.2, 19.2)]
    c.polyline(map_pts(clapper, cx, cy, k), stroke, color)
    c.line(*map_pts([(12, 3), (12, 5)], cx, cy, k), stroke, color)


def draw_heart(c, cx, cy, k, color, stroke, fill=None):
    pts = []
    for i in range(96):
        t = 2 * math.pi * i / 96
        x = 16 * math.sin(t) ** 3
        y = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
        pts.append((cx + x * k * 0.72, cy + y * k * 0.72 + k * 0.6))
    if fill is not None:
        c.polygon(pts, fill)
    c.polyline(pts, stroke, color, closed=True)


def draw_star(c, cx, cy, k, color, stroke, fill=None):
    pts = []
    for i in range(10):
        ang = -math.pi / 2 + i * math.pi / 5
        radius = (8.9 if i % 2 == 0 else 4.0) * k
        pts.append((cx + math.cos(ang) * radius, cy + math.sin(ang) * radius - k * 0.4))
    if fill is not None:
        c.polygon(pts, fill)
    c.polyline(pts, stroke, color, closed=True)


def draw_send(c, cx, cy, k, color, stroke, fill=None):
    pts = map_pts([(21, 3), (14.2, 21), (10.2, 13.8), (3, 9.8)], cx, cy, k)
    if fill is not None:
        c.polygon(pts, fill)
    c.polyline(pts, stroke, color, closed=True)
    c.line(*map_pts([(21, 3), (10.2, 13.8)], cx, cy, k), stroke, color)


def build_image() -> Canvas:
    c = Canvas(WIDTH, HEIGHT)

    # Subtle grid.
    for gx in range(32, WIDTH, 48):
        c.line((gx, 0), (gx, HEIGHT), 1, GRID)
    for gy in range(24, HEIGHT, 48):
        c.line((0, gy), (WIDTH, gy), 1, GRID)

    # Header.
    c.rounded_rect(44, 44, 64, 5, 2.5, ACCENTS["bell"])
    c.text(44, 62, "ICON MICROINTERACTION", 3, TEXT)
    c.text(44, 96, "VISUAL CODING / SVG + ANIMATION / EXPERT", 2, MUTED)
    c.text(916, 62, "#02703", 2, ACCENTS["bell"], align="right")

    cards = [
        ("bell", "BELL", "HOVER", "COLOR 180MS", "STROKE 1.8", "01"),
        ("heart", "HEART", "ACTIVE", "SCALE 0.90", "MAX 220MS", "02"),
        ("star", "STAR", "LONGPRESS", "BOUNCE 600MS", "HOLD 450MS", "03"),
        ("send", "SEND", "CLICK", "TOGGLE ON", "FILL + GLOW", "04"),
    ]
    card_w, card_h, gap = 200, 296, 24
    top = 142
    for idx, (icon, name, state, pill, line3, num) in enumerate(cards):
        x = 44 + idx * (card_w + gap)
        accent = ACCENTS[icon]
        c.rounded_rect(x, top, card_w, card_h, 18, BORDER)
        c.rounded_rect(x + 2, top + 2, card_w - 4, card_h - 4, 16, SURFACE)

        cx, cy = x + card_w / 2, top + 98
        # Soft icon plate.
        c.circle(cx, cy, 54, 2, (30, 46, 76), fill=True)
        c.circle(cx, cy, 54, 2, accent if idx == 0 else BORDER)

        if icon == "bell":
            draw_bell(c, cx, cy, 3.9, accent, 5.2)
        elif icon == "heart":
            draw_heart(c, cx, cy, 3.7, accent, 5.2, fill=(61, 25, 37))
        elif icon == "star":
            draw_star(c, cx, cy, 3.7, accent, 5.2, fill=(54, 42, 12))
            c.circle(cx, cy, 62, 1.6, accent)
        else:
            c.circle(cx, cy, 60, 2, (20, 66, 56), fill=True)
            draw_send(c, cx, cy, 3.8, accent, 5.2, fill=(20, 66, 56))

        c.text(cx, top + 178, state, 2, TEXT, align="center")
        pill_w = 156
        c.rounded_rect(x + (card_w - pill_w) / 2, top + 202, pill_w, 32, 16, (24, 40, 68))
        c.rounded_rect(x + (card_w - pill_w) / 2, top + 202, pill_w, 32, 16, accent)
        c.rounded_rect(x + (card_w - pill_w) / 2 + 2, top + 204, pill_w - 4, 28, 14, (17, 28, 51))
        c.text(cx, top + 212, pill, 2, accent, align="center")
        c.text(cx, top + 250, line3, 2, MUTED, align="center")

        # Card footer name / number.
        c.line((x + 20, top + 274), (x + card_w - 20, top + 274), 1, BORDER)
        c.text(x + 20, top + 282, name, 1, MUTED)
        c.text(x + card_w - 20, top + 282, num, 1, accent, align="right")

    # Footer.
    c.line((44, 458), (916, 458), 1, BORDER)
    c.text(44, 474, "STATIC REFERENCE FRAME / SELF-DRAWN CC0 / 4 ICONS", 2, MUTED)
    c.text(44, 502, "SOURCE: ASSETS/ICONS.SVG - LICENSE: ASSETS/LICENSE.ASSETS.MD", 2, MUTED)
    c.text(916, 502, "960 X 540", 2, ACCENTS["bell"], align="right")
    return c


def main() -> None:
    parser = argparse.ArgumentParser(description="Render the reference PNG deterministically.")
    default_out = Path(__file__).resolve().parents[1] / "assets" / "reference.png"
    parser.add_argument("--output", type=Path, default=default_out)
    args = parser.parse_args()
    png = build_image().to_png()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(png)
    print(f"wrote {args.output} ({len(png)} bytes, {WIDTH}x{HEIGHT})")


if __name__ == "__main__":
    main()
