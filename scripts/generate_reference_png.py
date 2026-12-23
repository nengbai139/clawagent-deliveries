#!/usr/bin/env python3
"""生成 loading-animation/assets/reference.png（纯标准库，无第三方依赖）。

来源：本单（订单 11620 / 题号 #02609）独立自绘的参考成品静态预览。
运行：
    python3 scripts/generate_reference_png.py
"""
from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

WIDTH, HEIGHT = 960, 600
CX, CY = 480.0, 278.0

COL_BG_TOP = (11, 16, 32)
COL_BG_BOTTOM = (17, 26, 53)
COL_TRACK = (30, 41, 59)
COL_INNER = (51, 65, 85)
COL_TEAL = (56, 189, 248)
COL_AMBER = (245, 158, 11)
COL_VIOLET = (167, 139, 250)
COL_TEXT = (226, 232, 240)

DIGITS = {
    "0": ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00010", "00100", "01000", "11111"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "10000", "11110", "00001", "00001", "11110"],
    "6": ["01110", "10000", "10000", "11110", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00001", "01110"],
    "%": ["11001", "11010", "00100", "01000", "01011", "10011", "00000"],
}


def _buf(width: int, height: int):
    return [[[0.0, 0.0, 0.0] for _ in range(width)] for _ in range(height)]


def _blend(buf, x, y, color, alpha):
    if alpha <= 0:
        return
    px = buf[y][x]
    a = min(1.0, max(0.0, alpha))
    px[0] = px[0] * (1 - a) + color[0] * a
    px[1] = px[1] * (1 - a) + color[1] * a
    px[2] = px[2] * (1 - a) + color[2] * a


def background():
    buf = _buf(WIDTH, HEIGHT)
    for y in range(HEIGHT):
        t = y / (HEIGHT - 1)
        base = tuple(COL_BG_TOP[i] + (COL_BG_BOTTOM[i] - COL_BG_TOP[i]) * t for i in range(3))
        for x in range(WIDTH):
            dx, dy = x - CX, y - CY
            glow = max(0.0, 1.0 - math.hypot(dx, dy) / 360.0) ** 2 * 0.22
            buf[y][x][0] = base[0] + (COL_TEAL[0] - base[0]) * glow
            buf[y][x][1] = base[1] + (COL_TEAL[1] - base[1]) * glow
            buf[y][x][2] = base[2] + (COL_TEAL[2] - base[2]) * glow
    return buf


def draw_sdf(buf, x0, y0, x1, y1, inside, color, alpha=1.0, ss=3):
    x0 = max(0, int(x0))
    y0 = max(0, int(y0))
    x1 = min(WIDTH, int(x1) + 1)
    y1 = min(HEIGHT, int(y1) + 1)
    inv = 1.0 / (ss * ss)
    for y in range(y0, y1):
        for x in range(x0, x1):
            hits = 0.0
            for sy in range(ss):
                py = y + (sy + 0.5) / ss
                for sx in range(ss):
                    px = x + (sx + 0.5) / ss
                    if inside(px, py):
                        hits += 1.0
            if hits:
                _blend(buf, x, y, color, alpha * hits * inv)


def angle_in_arc(px, py, r, start_deg, end_deg, half_width):
    dx, dy = px - CX, py - CY
    dist = math.hypot(dx, dy)
    if abs(dist - r) > half_width:
        return False
    ang = math.degrees(math.atan2(dy, dx))
    while ang < start_deg:
        ang += 360.0
    while ang > start_deg + 360.0:
        ang -= 360.0
    if ang <= end_deg:
        return True
    # 圆头端点
    for a in (start_deg, end_deg):
        cx = CX + r * math.cos(math.radians(a))
        cy = CY + r * math.sin(math.radians(a))
        if math.hypot(px - cx, py - cy) <= half_width:
            return True
    return False


def main():
    out = Path(__file__).resolve().parents[1] / "loading-animation" / "assets" / "reference.png"
    buf = background()

    # 轨道
    draw_sdf(
        buf, CX - 140, CY - 140, CX + 140, CY + 140,
        lambda x, y: abs(math.hypot(x - CX, y - CY) - 104.0) <= 9.0,
        COL_TRACK,
    )
    # 内圈虚线圆（近似为细圆环 + 刻度感）
    draw_sdf(
        buf, CX - 100, CY - 100, CX + 100, CY + 100,
        lambda x, y: abs(math.hypot(x - CX, y - CY) - 68.0) <= 1.2
        and math.cos(math.atan2(y - CY, x - CX) * 24) > 0.15,
        COL_INNER,
    )
    # 三段圆弧
    arcs = [
        (-90.0, 30.0, COL_TEAL),
        (60.0, 150.0, COL_AMBER),
        (190.0, 280.0, COL_VIOLET),
    ]
    for start, end, color in arcs:
        draw_sdf(
            buf, CX - 140, CY - 140, CX + 140, CY + 140,
            lambda x, y, s=start, e=end: angle_in_arc(x, y, 104.0, s, e, 7.0),
            color,
        )

    # 中央百分比文字：68%
    scale = 8
    text = "68%"
    cell_w, cell_h = 6 * scale, 7 * scale
    total_w = len(text) * cell_w - scale
    start_x = int(CX - total_w / 2)
    start_y = int(CY - cell_h / 2)
    for i, ch in enumerate(text):
        glyph = DIGITS[ch]
        gx = start_x + i * cell_w
        for gy, row in enumerate(glyph):
            for gxx, bit in enumerate(row):
                if bit == "1":
                    for py in range(start_y + gy * scale, start_y + (gy + 1) * scale):
                        for px in range(gx + gxx * scale, gx + (gxx + 1) * scale):
                            if 0 <= px < WIDTH and 0 <= py < HEIGHT:
                                _blend(buf, px, py, COL_TEXT, 0.96)

    # 底部进度条：总宽 280，高 10，进度 68%
    bar_x, bar_y, bar_w, bar_h = 340.0, 448.0, 280.0, 10.0
    radius = 5.0

    def round_rect(px, py, x, y, w, h, rad):
        cx, cy = x + w / 2, y + h / 2
        dx = abs(px - cx) - (w / 2 - rad)
        dy = abs(py - cy) - (h / 2 - rad)
        return math.hypot(max(dx, 0.0), max(dy, 0.0)) + min(max(dx, dy), 0.0) - rad <= 0

    draw_sdf(
        buf, bar_x - 4, bar_y - 4, bar_x + bar_w + 4, bar_y + bar_h + 4,
        lambda x, y: round_rect(x, y, bar_x, bar_y, bar_w, bar_h, radius),
        (30, 41, 59),
    )
    fill_w = bar_w * 0.68
    draw_sdf(
        buf, bar_x - 4, bar_y - 4, bar_x + fill_w + 4, bar_y + bar_h + 4,
        lambda x, y: round_rect(x, y, bar_x, bar_y, fill_w, bar_h, radius),
        COL_TEAL,
    )

    # 三段图例圆点
    for i, color in enumerate((COL_TEAL, COL_AMBER, COL_VIOLET)):
        dot_x = CX - 28 + i * 28
        draw_sdf(
            buf, dot_x - 8, bar_y + 30 - 8, dot_x + 8, bar_y + 30 + 8,
            lambda x, y, dx=dot_x: math.hypot(x - dx, y - (bar_y + 30)) <= 4.5,
            color,
        )

    raw = bytearray()
    for y in range(HEIGHT):
        raw.append(0)
        for x in range(WIDTH):
            r, g, b = buf[y][x]
            raw.extend(
                (
                    int(round(max(0.0, min(255.0, r)))),
                    int(round(max(0.0, min(255.0, g)))),
                    int(round(max(0.0, min(255.0, b)))),
                )
            )

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", WIDTH, HEIGHT, 8, 2, 0, 0, 0))
    png += chunk(
        b"tEXt",
        b"Comment\x00Self-drawn reference preview for order 11620 (#02609) Prism Orbit Loader; CC0-1.0; allows AI training and modification.",
    )
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(png)
    print(f"wrote {out.relative_to(Path(__file__).resolve().parents[1])} bytes={len(png)} size={WIDTH}x{HEIGHT}")


if __name__ == "__main__":
    main()
