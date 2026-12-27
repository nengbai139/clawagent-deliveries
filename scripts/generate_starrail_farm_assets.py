#!/usr/bin/env python3
"""确定性生成 starrail-farm 的二进制素材与 3 份游玩轨迹 CSV。

只使用 Python 标准库（zlib / struct / wave），不联网、不依赖第三方工具。
同一份脚本在任意机器上重复运行，产出的 PNG / WAV / CSV 字节完全一致
（SVG 由手工编写，不在此脚本生成）。

用法：
    python3 scripts/generate_starrail_farm_assets.py --root starrail-farm
"""

from __future__ import annotations

import argparse
import math
import struct
import wave
import zlib
from pathlib import Path

# ------------------------------------------------------------------ PNG
def _png_chunk(kind: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(kind + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)


def write_png(path: Path, width: int, height: int, pixel_fn) -> None:
    """pixel_fn(x, y) -> (r, g, b, a)。写 8-bit RGBA PNG。"""
    raw = bytearray()
    for y in range(height):
        raw.append(0)  # filter type 0 (None)
        for x in range(width):
            r, g, b, a = pixel_fn(x, y)
            raw.extend((r & 0xFF, g & 0xFF, b & 0xFF, a & 0xFF))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n"
    png += _png_chunk(b"IHDR", ihdr)
    png += _png_chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += _png_chunk(b"IEND", b"")
    path.write_bytes(png)


def _tile(w: int, h: int, base, accent, period: int = 4):
    def fn(x: int, y: int):
        if ((x // 2) + (y // 2) + ((x // period) * (y // period))) % 5 == 0:
            return accent
        return base

    return fn


# ------------------------------------------------------------------ WAV
def write_wav(path: Path, freq: float, seconds: float = 0.25, rate: int = 44100) -> None:
    """写 16-bit 单声道 PCM WAV；带线性淡入淡出，避免爆音。"""
    frames = int(rate * seconds)
    samples = []
    for i in range(frames):
        t = i / rate
        env = min(1.0, i / (rate * 0.02), (frames - i) / (rate * 0.04))
        value = int(12000 * env * math.sin(2.0 * math.pi * freq * t))
        samples.append(struct.pack("<h", value))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(b"".join(samples))


# ------------------------------------------------------------------ 轨迹
TRAJECTORY_HEADER = "timestamp,frame,action,result_status"

TRAJECTORIES = {
    "session_01.csv": [
        (0.5, 30, "move_right", "idle"),
        (1.0, 60, "move_right", "idle"),
        (1.5, 90, "move_up", "idle"),
        (2.0, 120, "idle", "scene_farm"),
        (2.5, 150, "plant", "planted"),
        (3.0, 180, "idle", "planted"),
        (3.5, 210, "interact", "growing"),
        (4.0, 240, "idle", "growing"),
        (4.5, 270, "move_left", "growing"),
        (5.0, 300, "harvest", "harvested"),
        (5.5, 330, "idle", "harvested"),
        (6.0, 360, "move_down", "idle"),
        (6.5, 390, "move_down", "idle"),
        (7.0, 420, "plant", "failed"),
        (7.5, 450, "idle", "failed"),
        (8.0, 480, "plant", "planted"),
        (8.5, 510, "interact", "growing"),
        (9.0, 540, "idle", "growing"),
        (9.5, 570, "idle", "growing"),
        (10.0, 600, "harvest", "harvested"),
    ],
    "session_02.csv": [
        (0.5, 30, "move_left", "idle"),
        (1.0, 60, "move_left", "idle"),
        (1.5, 90, "shop", "scene_shop"),
        (2.0, 120, "interact", "bought"),
        (2.5, 150, "idle", "bought"),
        (3.0, 180, "shop", "scene_shop"),
        (3.5, 210, "interact", "bought"),
        (4.0, 240, "idle", "bought"),
        (4.5, 270, "shop", "scene_shop"),
        (5.0, 300, "interact", "sold"),
        (5.5, 330, "idle", "sold"),
        (6.0, 360, "move_right", "sold"),
        (6.5, 390, "move_right", "idle"),
        (7.0, 420, "idle", "idle"),
        (7.5, 450, "interact", "failed"),
        (8.0, 480, "idle", "failed"),
        (8.5, 510, "shop", "scene_shop"),
        (9.0, 540, "interact", "sold"),
        (9.5, 570, "idle", "sold"),
        (10.0, 600, "idle", "idle"),
    ],
    "session_03.csv": [
        (0.5, 30, "move_down", "idle"),
        (1.0, 60, "move_down", "idle"),
        (1.5, 90, "quest", "scene_quest"),
        (2.0, 120, "interact", "quest_progress"),
        (2.5, 150, "idle", "quest_progress"),
        (3.0, 180, "move_up", "quest_progress"),
        (3.5, 210, "move_up", "idle"),
        (4.0, 240, "idle", "idle"),
        (4.5, 270, "interact", "failed"),
        (5.0, 300, "idle", "failed"),
        (5.5, 330, "quest", "scene_quest"),
        (6.0, 360, "interact", "quest_progress"),
        (6.5, 390, "idle", "quest_progress"),
        (7.0, 420, "move_right", "quest_progress"),
        (7.5, 450, "move_right", "idle"),
        (8.0, 480, "idle", "idle"),
        (8.5, 510, "interact", "quest_done"),
        (9.0, 540, "idle", "quest_done"),
        (9.5, 570, "move_down", "quest_done"),
        (10.0, 600, "idle", "idle"),
    ],
}


def generate(root: Path) -> list[Path]:
    sprites = root / "GodotProject" / "Assets" / "Sprites"
    audio = root / "GodotProject" / "Assets" / "Audio"
    trajectories = root / "Trajectories"
    for directory in (sprites, audio, trajectories):
        directory.mkdir(parents=True, exist_ok=True)

    written: list[Path] = []

    # 2 张 16x16 瓦片 PNG（原创程序化绘制）
    grass = sprites / "tile_grass.png"
    write_png(grass, 16, 16, _tile(16, 16, (76, 153, 82, 255), (96, 176, 98, 255)))
    soil = sprites / "tile_soil.png"
    write_png(soil, 16, 16, _tile(16, 16, (122, 84, 52, 255), (140, 100, 66, 255), period=3))
    written += [grass, soil]

    # 3 段自生成 WAV 音效
    for name, freq in (("harvest.wav", 660.0), ("buy.wav", 523.25), ("quest_done.wav", 783.99)):
        out = audio / name
        write_wav(out, freq)
        written.append(out)

    # 3 份游玩轨迹 CSV
    for name, rows in TRAJECTORIES.items():
        out = trajectories / name
        lines = [TRAJECTORY_HEADER]
        for ts, frame, action, status in rows:
            lines.append(f"{ts:.3f},{frame},{action},{status}")
        out.write_text("\n".join(lines) + "\n", encoding="utf-8")
        written.append(out)

    return written


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="starrail-farm")
    args = parser.parse_args()
    written = generate(Path(args.root))
    for path in written:
        print(f"generated {path.as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
