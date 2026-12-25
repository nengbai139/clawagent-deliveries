#!/usr/bin/env python3
"""生成 assets/reference-home.png 与 assets/reference-detail.png。

两张参考图完全由本脚本用纯 Python 标准库（zlib + struct）绘制，
不读取任何外部图片、不依赖 Pillow，输出字节确定可复现。
素材来源与许可证见 assets/LICENSE.assets.md（自绘，CC0-1.0，允许训练与改写）。

用法：
    python3 scripts/generate_assets.py
    python3 scripts/generate_assets.py --out-dir /tmp/out
"""

from __future__ import annotations

import argparse
import hashlib
import struct
import zlib
from pathlib import Path

WIDTH = 1200
HEIGHT = 1000

COLORS = {
    "bg": "#f5f7fb",
    "surface": "#ffffff",
    "surface_alt": "#eef2f9",
    "ink": "#14181f",
    "muted": "#465270",
    "line": "#d5dcea",
    "brand": "#0b4fd6",
    "brand_dark": "#083b9f",
    "brand_soft": "#e8efff",
    "accent": "#c2410c",
    "yellow": "#ffd166",
    "white": "#ffffff",
    "shadow": "#e7ecf5",
    "tech": "#0b4fd6",
    "finance": "#8a4b08",
    "culture": "#7c2d8a",
    "sports": "#0f6b4f",
    "health": "#a12b3a",
    "city": "#3d4a5c",
}

FONT = {
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    "C": ("01111", "10000", "10000", "10000", "10000", "10000", "01111"),
    "D": ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "F": ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    "G": ("01110", "10001", "10000", "10111", "10001", "10001", "01110"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "I": ("11111", "00100", "00100", "00100", "00100", "00100", "11111"),
    "J": ("00111", "00010", "00010", "00010", "10010", "10010", "01100"),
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
    "W": ("10001", "10001", "10001", "10101", "10101", "11011", "10001"),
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
    "-": ("00000", "00000", "00000", "11111", "00000", "00000", "00000"),
    "/": ("00001", "00001", "00010", "00100", "01000", "10000", "10000"),
    ".": ("00000", "00000", "00000", "00000", "00000", "00110", "00110"),
    ":": ("00000", "00110", "00110", "00000", "00110", "00110", "00000"),
    ">": ("01000", "00100", "00010", "00001", "00010", "00100", "01000"),
    " ": ("00000", "00000", "00000", "00000", "00000", "00000", "00000"),
}


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return (int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16))


class Canvas:
    def __init__(self, width: int = WIDTH, height: int = HEIGHT, bg: str = "bg") -> None:
        self.width = width
        self.height = height
        color = hex_to_rgb(COLORS[bg])
        self.pixels = bytearray(color * (width * height))

    def _set(self, x: int, y: int, rgb: tuple[int, int, int]) -> None:
        if 0 <= x < self.width and 0 <= y < self.height:
            pos = (y * self.width + x) * 3
            self.pixels[pos : pos + 3] = bytes(rgb)

    def rect(self, x: int, y: int, w: int, h: int, color: str) -> None:
        rgb = hex_to_rgb(COLORS[color])
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(self.width, x + w)
        y1 = min(self.height, y + h)
        row = bytes(rgb) * max(0, x1 - x0)
        for yy in range(y0, y1):
            start = (yy * self.width + x0) * 3
            self.pixels[start : start + len(row)] = row

    def round_rect(self, x: int, y: int, w: int, h: int, radius: int, color: str) -> None:
        rgb = hex_to_rgb(COLORS[color])
        r = max(0, min(radius, w // 2, h // 2))
        for yy in range(max(0, y), min(self.height, y + h)):
            dy = 0
            if yy < y + r:
                dy = (y + r) - yy
            elif yy >= y + h - r:
                dy = yy - (y + h - r - 1)
            inset = 0
            if dy > 0:
                # 圆角：按行内缩，近似圆弧
                inset = r - int((r * r - dy * dy) ** 0.5)
            x0 = max(0, x + inset)
            x1 = min(self.width, x + w - inset)
            if x1 > x0:
                start = (yy * self.width + x0) * 3
                self.pixels[start : start + (x1 - x0) * 3] = bytes(rgb) * (x1 - x0)

    def circle(self, cx: int, cy: int, radius: int, color: str) -> None:
        rgb = hex_to_rgb(COLORS[color])
        r2 = radius * radius
        for yy in range(max(0, cy - radius), min(self.height, cy + radius + 1)):
            dy = yy - cy
            span = int((r2 - dy * dy) ** 0.5)
            x0 = max(0, cx - span)
            x1 = min(self.width, cx + span + 1)
            if x1 > x0:
                start = (yy * self.width + x0) * 3
                self.pixels[start : start + (x1 - x0) * 3] = bytes(rgb) * (x1 - x0)

    def text(self, x: int, y: int, text: str, scale: int, color: str) -> None:
        rgb = hex_to_rgb(COLORS[color])
        cursor = x
        for ch in text.upper():
            glyph = FONT.get(ch, FONT[" "])
            for row_index, row in enumerate(glyph):
                for col_index, bit in enumerate(row):
                    if bit == "1":
                        self.rect(
                            cursor + col_index * scale,
                            y + row_index * scale,
                            scale,
                            scale,
                            color,
                        )
            cursor += 6 * scale

    def to_png(self) -> bytes:
        raw = bytearray()
        stride = self.width * 3
        for yy in range(self.height):
            raw.append(0)
            raw.extend(self.pixels[yy * stride : (yy + 1) * stride])

        def chunk(tag: bytes, payload: bytes) -> bytes:
            return (
                struct.pack(">I", len(payload))
                + tag
                + payload
                + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)
            )

        ihdr = struct.pack(">IIBBBBB", self.width, self.height, 8, 2, 0, 0, 0)
        return (
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b"")
        )


def draw_header(canvas: Canvas) -> None:
    canvas.rect(0, 0, WIDTH, 72, "surface")
    canvas.rect(0, 72, WIDTH, 1, "line")
    canvas.round_rect(48, 18, 36, 36, 9, "brand")
    canvas.circle(30 + 36, 36, 7, "yellow")
    canvas.circle(62, 36, 8, "white")
    canvas.text(96, 26, "QINGHE NEWS", 3, "ink")
    nav_items = ["HOME", "ALL NEWS", "TECH", "FINANCE", "CULTURE"]
    x = 690
    for index, item in enumerate(nav_items):
        color = "brand" if index == 0 else "ink"
        canvas.text(x, 30, item, 2, color)
        x += len(item) * 12 + 22


def draw_footer_note(canvas: Canvas, filename: str) -> None:
    canvas.rect(0, 976, WIDTH, 1, "line")
    canvas.text(48, 984, f"{filename} / 1200X1000 / SELF-DRAWN CC0-1.0 / FICTIONAL DATA", 1, "muted")


def draw_home() -> bytes:
    canvas = Canvas()
    draw_header(canvas)

    # 主视觉卡片
    canvas.round_rect(48, 104, 1104, 260, 16, "shadow")
    canvas.round_rect(48, 100, 1104, 260, 16, "surface")
    canvas.text(84, 130, "DAILY BRIEF / FICTIONAL DATA", 2, "brand_dark")
    canvas.rect(84, 164, 470, 24, "ink")
    canvas.rect(84, 196, 400, 24, "ink")
    canvas.rect(84, 228, 330, 24, "ink")
    canvas.rect(84, 272, 430, 10, "muted")
    canvas.rect(84, 290, 360, 10, "muted")
    canvas.round_rect(84, 320, 132, 40, 8, "brand")
    canvas.text(100, 335, "READ MORE", 2, "white")

    canvas.round_rect(700, 128, 420, 204, 14, "brand_dark")
    canvas.round_rect(700, 128, 420, 196, 14, "brand")
    canvas.text(724, 150, "DAILY BRIEF", 2, "white")
    canvas.circle(1040, 186, 34, "yellow")
    canvas.rect(724, 246, 300, 14, "white")
    canvas.rect(724, 270, 210, 14, "brand_soft")
    canvas.circle(734, 306, 5, "yellow")
    canvas.circle(750, 306, 5, "yellow")
    canvas.circle(766, 306, 5, "yellow")

    # 分类
    canvas.text(48, 394, "CATEGORIES", 3, "ink")
    canvas.text(316, 402, "6 CHANNELS / 12 STORIES", 2, "muted")
    categories = [
        ("tech", "TECH", "CITY DIGITAL / OPEN SOURCE", 2),
        ("finance", "FINANCE", "SMALL SHOP / COST WATCH", 2),
        ("culture", "CULTURE", "READING ROOM / DIALECT", 2),
        ("sports", "SPORTS", "MARATHON / COMMUNITY", 2),
        ("health", "HEALTH", "FLU SEASON / STRETCH", 2),
        ("city", "CITY", "METRO / POCKET PARK", 2),
    ]
    positions = [(48, 434), (412, 434), (776, 434), (48, 554), (412, 554), (776, 554)]
    for (cat_id, name, desc, count), (x, y) in zip(categories, positions):
        canvas.round_rect(x, y + 3, 352, 106, 14, "shadow")
        canvas.round_rect(x, y, 352, 106, 14, "surface")
        canvas.round_rect(x, y, 8, 106, 4, cat_id)
        canvas.text(x + 26, y + 20, name, 2, "ink")
        canvas.rect(x + 26, y + 48, 250, 8, "muted")
        canvas.text(x + 26, y + 72, f"{count} STORIES", 2, "brand_dark")

    # 最新资讯
    canvas.text(48, 692, "LATEST", 3, "ink")
    canvas.text(1010, 700, "VIEW ALL 12 >", 2, "brand_dark")
    rows = [
        ("tech", "TECH", "2026-12-14"),
        ("finance", "FINANCE", "2026-12-13"),
        ("health", "HEALTH", "2026-12-12"),
    ]
    for index, (cat_id, label, date_text) in enumerate(rows):
        y = 734 + index * 78
        canvas.round_rect(48, y + 3, 1104, 68, 12, "shadow")
        canvas.round_rect(48, y, 1104, 68, 12, "surface")
        canvas.round_rect(48, y, 7, 68, 3, cat_id)
        canvas.round_rect(72, y + 18, 74, 24, 12, cat_id)
        canvas.text(84, y + 26, label, 1, "white")
        canvas.rect(166, y + 16, 520, 14, "ink")
        canvas.rect(166, y + 42, 680, 8, "muted")
        canvas.text(1010, y + 24, date_text, 2, "muted")

    draw_footer_note(canvas, "REFERENCE-HOME.PNG")
    return canvas.to_png()


def draw_detail() -> bytes:
    canvas = Canvas()
    draw_header(canvas)

    canvas.text(48, 92, "HOME / CITY / ARTICLE", 2, "muted")

    # 正文卡片
    canvas.round_rect(48, 124, 740, 820, 16, "shadow")
    canvas.round_rect(48, 120, 740, 820, 16, "surface")
    canvas.round_rect(80, 148, 92, 24, 12, "city")
    canvas.text(94, 156, "CITY", 1, "white")
    canvas.rect(80, 190, 620, 26, "ink")
    canvas.rect(80, 228, 520, 26, "ink")
    canvas.rect(80, 266, 380, 26, "ink")
    canvas.rect(80, 312, 620, 10, "muted")
    canvas.rect(80, 330, 560, 10, "muted")
    canvas.text(80, 360, "2026-12-09 / QINGHE CITY / 4 MIN", 2, "muted")
    for index, tag in enumerate(["METRO", "QUIET", "TRANSIT"]):
        tx = 80 + index * 88
        canvas.round_rect(tx, 392, 78, 24, 12, "surface_alt")
        canvas.text(tx + 10, 400, tag, 1, "ink")

    canvas.round_rect(80, 438, 676, 170, 12, "brand_dark")
    canvas.round_rect(80, 438, 676, 160, 12, "brand")
    canvas.text(104, 460, "FEATURE VISUAL / FICTIONAL", 2, "white")
    canvas.circle(690, 500, 44, "yellow")
    canvas.rect(104, 528, 360, 14, "white")
    canvas.rect(104, 552, 260, 14, "brand_soft")

    paragraph_tops = [636, 720, 804, 888]
    widths = [
        (676, 640, 600),
        (676, 610, 530),
        (676, 650, 420),
        (500, 0, 0),
    ]
    for top, line_widths in zip(paragraph_tops, widths):
        for offset, width in enumerate(line_widths):
            if width:
                canvas.rect(80, top + offset * 22, width, 10, "muted")

    # 相关阅读侧栏
    canvas.text(820, 130, "RELATED", 3, "ink")
    canvas.text(1000, 138, "MAX 3", 2, "muted")
    related = [
        ("city", "CITY", "POCKET PARK OPENS", "2026-12-03"),
        ("tech", "TECH", "TRAFFIC LIGHT TRIAL", "2026-12-14"),
        ("sports", "SPORTS", "MARATHON WEEKEND", "2026-12-11"),
    ]
    for index, (cat_id, label, title, date_text) in enumerate(related):
        y = 174 + index * 122
        canvas.round_rect(820, y + 3, 332, 104, 12, "shadow")
        canvas.round_rect(820, y, 332, 104, 12, "surface")
        canvas.round_rect(820, y, 6, 104, 3, cat_id)
        canvas.round_rect(840, y + 16, 64, 20, 10, cat_id)
        canvas.text(850, y + 23, label, 1, "white")
        canvas.rect(840, y + 50, 250, 12, "ink")
        canvas.rect(840, y + 70, 190, 8, "muted")
        canvas.text(840, y + 84, date_text, 1, "muted")

    canvas.round_rect(820, 560, 332, 166, 14, "surface_alt")
    canvas.text(844, 582, "TASK NOTES", 2, "brand_dark")
    for index in range(4):
        canvas.rect(844, 614 + index * 24, 270 - index * 38, 10, "muted")

    canvas.round_rect(820, 750, 332, 120, 14, "surface")
    canvas.text(844, 772, "ERROR STATE", 2, "accent")
    canvas.rect(844, 804, 260, 10, "muted")
    canvas.rect(844, 826, 200, 10, "muted")

    draw_footer_note(canvas, "REFERENCE-DETAIL.PNG")
    return canvas.to_png()


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate self-drawn reference PNG assets.")
    parser.add_argument(
        "--out-dir",
        default=str(Path(__file__).resolve().parents[1] / "assets"),
        help="Output directory (default: news-portal/assets).",
    )
    args = parser.parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = {
        "reference-home.png": draw_home(),
        "reference-detail.png": draw_detail(),
    }
    for name, payload in outputs.items():
        path = out_dir / name
        path.write_bytes(payload)
        digest = hashlib.sha256(payload).hexdigest()
        print(f"wrote {name} bytes={len(payload)} sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
