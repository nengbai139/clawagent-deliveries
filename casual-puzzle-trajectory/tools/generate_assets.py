#!/usr/bin/env python3
"""生成 `game/assets/` 下的全部原创素材（SVG 图块与合成 WAV 音效）。

所有素材均为本项目原创、无第三方来源，以 CC0-1.0 发布。
脚本仅依赖 Python 标准库，可重复执行；输出内容逐字节确定。

用法：
    python3 tools/generate_assets.py
"""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "game" / "assets"

TILES = [
    ("tile-amber.svg", "#f6b73c", "#b86b00", "circle"),
    ("tile-coral.svg", "#f2796b", "#9f2f25", "diamond"),
    ("tile-jade.svg", "#54c08a", "#1d7050", "hexagon"),
    ("tile-sky.svg", "#5aa9e6", "#1d5d96", "star"),
    ("tile-violet.svg", "#9a7be0", "#4d338f", "leaf"),
    ("tile-sand.svg", "#d9c27c", "#7d6428", "wave"),
]


def tile_svg(light: str, dark: str, glyph: str) -> str:
    cx = cy = 48
    if glyph == "circle":
        shape = f'<circle cx="{cx}" cy="{cy}" r="20" fill="{dark}" fill-opacity="0.85"/>'
    elif glyph == "diamond":
        shape = f'<polygon points="48,22 74,48 48,74 22,48" fill="{dark}" fill-opacity="0.85"/>'
    elif glyph == "hexagon":
        pts = " ".join(
            f"{48 + 22 * math.cos(math.radians(a)):.1f},{48 + 22 * math.sin(math.radians(a)):.1f}"
            for a in range(0, 360, 60)
        )
        shape = f'<polygon points="{pts}" fill="{dark}" fill-opacity="0.85"/>'
    elif glyph == "star":
        pts = []
        for i in range(10):
            radius = 24 if i % 2 == 0 else 11
            angle = math.radians(-90 + i * 36)
            pts.append(f"{48 + radius * math.cos(angle):.1f},{48 + radius * math.sin(angle):.1f}")
        shape = f'<polygon points="{" ".join(pts)}" fill="{dark}" fill-opacity="0.85"/>'
    elif glyph == "leaf":
        shape = (
            f'<path d="M48 20 C68 32 68 60 48 76 C28 60 28 32 48 20 Z" '
            f'fill="{dark}" fill-opacity="0.85"/>'
            f'<line x1="48" y1="28" x2="48" y2="70" stroke="{light}" stroke-width="4" stroke-linecap="round"/>'
        )
    else:  # wave
        shape = (
            f'<path d="M24 54 Q36 38 48 54 T72 54" fill="none" stroke="{dark}" '
            f'stroke-width="10" stroke-linecap="round"/>'
        )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="0 0 96 96" role="img">
  <defs>
    <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="{light}"/>
      <stop offset="1" stop-color="{dark}"/>
    </linearGradient>
  </defs>
  <rect x="4" y="4" width="88" height="88" rx="18" fill="url(#g)" stroke="{dark}" stroke-width="4"/>
  <rect x="12" y="12" width="72" height="72" rx="12" fill="#ffffff" fill-opacity="0.14"/>
  {shape}
</svg>
"""


OBSTACLE_SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="0 0 96 96" role="img">
  <rect x="4" y="4" width="88" height="88" rx="12" fill="#5b4a3a" stroke="#2f251d" stroke-width="4"/>
  <path d="M12 20 L40 12 L84 24 L78 68 L48 84 L14 70 Z" fill="#7a634d" stroke="#2f251d" stroke-width="3"/>
  <path d="M22 34 L74 52 M28 60 L68 28" stroke="#3f3128" stroke-width="6" stroke-linecap="round"/>
  <rect x="34" y="40" width="28" height="18" rx="4" fill="#c9a66b" stroke="#2f251d" stroke-width="3"/>
</svg>
"""

BACKDROP_SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="640" height="640" viewBox="0 0 640 640" role="img">
  <defs>
    <radialGradient id="bg" cx="50%" cy="40%" r="75%">
      <stop offset="0" stop-color="#2f3b57"/>
      <stop offset="1" stop-color="#141a29"/>
    </radialGradient>
  </defs>
  <rect width="640" height="640" fill="url(#bg)"/>
  <circle cx="120" cy="110" r="70" fill="#ffffff" fill-opacity="0.04"/>
  <circle cx="540" cy="180" r="110" fill="#ffffff" fill-opacity="0.03"/>
  <circle cx="330" cy="580" r="150" fill="#ffffff" fill-opacity="0.03"/>
</svg>
"""


def write_wav(path: Path, notes: list[tuple[float, float, float]], sample_rate: int = 22050) -> None:
    """用正弦波合成短音效：notes = [(frequency_hz, start_s, duration_s), ...]。"""
    total = max(start + dur for _, start, dur in notes) + 0.02
    n_samples = int(total * sample_rate)
    samples = [0.0] * n_samples
    for freq, start, dur in notes:
        begin = int(start * sample_rate)
        length = int(dur * sample_rate)
        for i in range(length):
            if begin + i >= n_samples:
                break
            t = i / sample_rate
            # 线性淡入淡出，避免爆音
            envelope = min(1.0, i / (0.008 * sample_rate), (length - i) / (0.02 * sample_rate))
            samples[begin + i] += 0.32 * envelope * math.sin(2 * math.pi * freq * t)
    frames = bytearray()
    for value in samples:
        clipped = max(-1.0, min(1.0, value))
        frames += struct.pack("<h", int(clipped * 32767))
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(bytes(frames))


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    for name, light, dark, glyph in TILES:
        (ASSETS / name).write_text(tile_svg(light, dark, glyph), encoding="utf-8")
    (ASSETS / "obstacle-crate.svg").write_text(OBSTACLE_SVG, encoding="utf-8")
    (ASSETS / "backdrop.svg").write_text(BACKDROP_SVG, encoding="utf-8")

    write_wav(ASSETS / "sfx-swap.wav", [(440.0, 0.0, 0.09), (554.37, 0.05, 0.09)])
    write_wav(ASSETS / "sfx-match.wav", [(659.25, 0.0, 0.10), (880.0, 0.07, 0.14)])
    write_wav(ASSETS / "sfx-cascade.wav", [(523.25, 0.0, 0.08), (783.99, 0.06, 0.10), (1046.5, 0.12, 0.12)])
    write_wav(ASSETS / "sfx-win.wav", [(523.25, 0.0, 0.12), (659.25, 0.12, 0.12), (783.99, 0.24, 0.22)])
    print(f"generated {len(TILES) + 2 + 4} files under {ASSETS.relative_to(ROOT.parent)}")


if __name__ == "__main__":
    main()
