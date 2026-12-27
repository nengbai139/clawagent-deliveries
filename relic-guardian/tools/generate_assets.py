#!/usr/bin/env python3
"""确定性生成「遗迹守卫者」原创像素素材与提示音（仅用 Python 标准库）。

用法（在仓库根目录）：
    python relic-guardian/tools/generate_assets.py

所有图案/波形均由本脚本从固定种子算出，不含任何第三方素材，
因此来源可追溯、授权覆盖 AI 训练与改写（见 LICENSE.sources.md）。
"""

from __future__ import annotations

import argparse
import math
import struct
import wave
import zlib
from pathlib import Path

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def write_png(path: Path, width: int, height: int, pixel_fn) -> None:
    """写 8 位 RGBA PNG；pixel_fn(x, y) -> (r, g, b, a)。"""
    if width <= 0 or height <= 0:
        raise ValueError("width/height must be positive")
    raw = bytearray()
    for y in range(height):
        raw.append(0)  # 每行 filter type 0
        for x in range(width):
            red, green, blue, alpha = pixel_fn(x, y)
            raw.extend((red & 0xFF, green & 0xFF, blue & 0xFF, alpha & 0xFF))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    payload = (
        PNG_SIGNATURE
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + _png_chunk(b"IEND", b"")
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)


def make_player():
    def pixel(x, y):
        # 斗篷守卫：深青身体 + 金色胸章 + 两只浅色眼睛
        if y < 4 and 6 <= x < 18 and (x + y) % 5 != 0:
            return (238, 196, 92, 255)  # 头盔
        if 4 <= x < 20 and 4 <= y < 22:
            if (x, y) in ((9, 10), (14, 10)):
                return (240, 248, 255, 255)
            if 10 <= x < 14 and 14 <= y < 18:
                return (238, 196, 92, 255)
            return (34, 108, 116, 255)
        if 6 <= x < 18 and 22 <= y < 24:
            return (26, 62, 68, 255)
        return (0, 0, 0, 0)

    return 24, 24, pixel


def make_ground():
    def pixel(x, y):
        if y == 0:
            return (112, 168, 104, 255)  # 顶部苔藓
        base = 88 + ((x * 7 + y * 13) % 17) - 8
        if (x + y * 2) % 11 == 0:
            return (max(0, base - 30), max(0, base - 24), max(0, base - 18), 255)
        return (min(255, base + 22), min(255, base + 12), min(255, base), 255)

    return 32, 16, pixel


def make_relic():
    def pixel(x, y):
        # 菱形遗物核心：外层金边、内层青蓝
        dist = abs(x - 7.5) + abs(y - 11.5)
        if dist <= 5.5 and dist > 4.0:
            return (238, 196, 92, 255)
        if dist <= 4.0:
            shade = int(40 + 80 * (y / 24.0))
            return (64, 160 + shade // 4, 220, 255)
        return (0, 0, 0, 0)

    return 16, 24, pixel


def make_hazard():
    def pixel(x, y):
        if 0 <= y < 16 and ((x // 4 + y // 4) % 2 == 0):
            return (190, 58, 58, 255)
        if 0 <= y < 16:
            return (92, 28, 28, 255)
        return (0, 0, 0, 0)

    return 24, 16, pixel


def make_background():
    def pixel(x, y):
        # 遗迹远景：垂直渐变 + 稀疏石柱剪影
        pillar = (x % 16 in (2, 3, 4)) and y > 20
        if pillar:
            return (42, 50, 70, 255)
        wave = int(10 * math.sin((x + y) / 9.0))
        return (26 + wave, 34 + wave, 58 + wave, 255)

    return 64, 64, pixel


def write_wav(path: Path, duration_seconds: float, freq_start: float, freq_end: float) -> None:
    """写 16-bit mono 22050Hz 单声道正弦扫频 WAV。"""
    if duration_seconds <= 0:
        raise ValueError("duration must be positive")
    sample_rate = 22050
    total_frames = int(sample_rate * duration_seconds)
    frames = bytearray()
    phase = 0.0
    for index in range(total_frames):
        progress = index / max(1, total_frames - 1)
        freq = freq_start + (freq_end - freq_start) * progress
        phase += 2.0 * math.pi * freq / sample_rate
        envelope = 1.0 - progress
        sample = int(12000 * envelope * math.sin(phase))
        frames.extend(struct.pack("<h", sample))
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(bytes(frames))


def generate_all(out_dir: Path) -> list[Path]:
    sprites_dir = out_dir / "UnityProject" / "Assets" / "Sprites"
    audio_dir = out_dir / "UnityProject" / "Assets" / "Audio"
    written: list[Path] = []

    for name, factory in (
        ("player.png", make_player),
        ("tile_ground.png", make_ground),
        ("relic.png", make_relic),
        ("hazard.png", make_hazard),
        ("background.png", make_background),
    ):
        width, height, pixel_fn = factory()
        target = sprites_dir / name
        write_png(target, width, height, pixel_fn)
        written.append(target)

    for name, duration, start_hz, end_hz in (
        ("jump.wav", 0.18, 420.0, 760.0),
        ("collect.wav", 0.16, 880.0, 1320.0),
        ("hit.wav", 0.24, 240.0, 120.0),
    ):
        target = audio_dir / name
        write_wav(target, duration, start_hz, end_hz)
        written.append(target)

    return written


def main() -> int:
    parser = argparse.ArgumentParser(description="生成遗迹守卫者原创素材")
    parser.add_argument(
        "--out",
        default=str(Path(__file__).resolve().parents[1]),
        help="relic-guardian 根目录（默认：脚本上一级目录）",
    )
    args = parser.parse_args()
    written = generate_all(Path(args.out))
    for path in written:
        print(f"generated {path.relative_to(Path(args.out)).as_posix()} ({path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
