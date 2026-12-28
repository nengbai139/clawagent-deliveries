"""把 ``Game.snapshot`` 渲染为 1280×720 PNG 帧（Pillow）.

颜色约定：
- 普通目标：青色；金色目标：黄色；炸弹：红色。
- 顶部 HUD 显示 version / scene_id / score / combo / lives / 剩余时间。
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Optional

from .game import (
    FRAME_MS,
    FRAME_RATE_HZ,
    HEIGHT,
    MAX_LIVES,
    SCENE_ID,
    TARGET_SCORE_GOAL,
    TOTAL_FRAMES,
    VERSION,
    WIDTH,
)

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError as exc:  # pragma: no cover - exercised only when Pillow missing
    raise SystemExit(
        "Pillow is required to render trajectory frames: python -m pip install Pillow"
    ) from exc

BG = (16, 24, 40)
PANEL = (24, 36, 62)
GRID = (36, 52, 86)
HUD = (230, 238, 250)
MUTED = (140, 160, 195)
COLORS = {
    "normal": ((56, 189, 248), (12, 74, 110)),
    "gold": ((250, 204, 21), (120, 90, 8)),
    "bomb": ((248, 113, 113), (127, 29, 29)),
}


def _load_font(size: int):
    for name in ("DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


_FONT_HUD = None
_FONT_BIG = None
_FONT_SMALL = None


def _fonts():
    global _FONT_HUD, _FONT_BIG, _FONT_SMALL
    if _FONT_HUD is None:
        _FONT_HUD = _load_font(24)
        _FONT_BIG = _load_font(34)
        _FONT_SMALL = _load_font(14)
    return _FONT_HUD, _FONT_BIG, _FONT_SMALL


def render_frame(snapshot: Dict[str, object], out_path: Optional[Path] = None):
    """渲染一帧并返回 PIL.Image；给出 out_path 时同时保存 PNG."""
    img = Image.new("RGB", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(img)
    font_hud, font_big, font_small = _fonts()

    frame = int(snapshot["frame"])  # type: ignore[arg-type]
    score = int(snapshot["score"])  # type: ignore[arg-type]
    combo = int(snapshot["combo"])  # type: ignore[arg-type]
    lives = int(snapshot["lives"])  # type: ignore[arg-type]

    # 顶部 HUD
    draw.rectangle([0, 0, WIDTH, 108], fill=PANEL)
    draw.text((24, 14), f"SCORE {score:04d} / {TARGET_SCORE_GOAL}", fill=HUD, font=font_big)
    draw.text((460, 18), f"COMBO x{combo}", fill=(250, 204, 21), font=font_hud)
    draw.text((700, 18), f"LIVES {lives}/{MAX_LIVES}", fill=(248, 113, 113), font=font_hud)
    remaining_s = max(0, (TOTAL_FRAMES - frame) * FRAME_MS) / 1000.0
    draw.text((940, 18), f"TIME {remaining_s:04.1f}s", fill=HUD, font=font_hud)
    draw.text(
        (24, 76),
        f"{VERSION} / {SCENE_ID} / frame {frame:04d} / {FRAME_RATE_HZ}FPS",
        fill=MUTED,
        font=font_small,
    )

    # 场地网格
    draw.rectangle([40, 124, WIDTH - 40, HEIGHT - 24], outline=GRID, width=2)
    for x in range(40, WIDTH - 40, 80):
        draw.line([x, 124, x, HEIGHT - 24], fill=(26, 38, 64))
    for y in range(124, HEIGHT - 24, 80):
        draw.line([40, y, WIDTH - 40, y], fill=(26, 38, 64))

    # 目标
    for t in snapshot.get("targets", []):  # type: ignore[union-attr]
        kind = str(t["kind"])
        fill, outline = COLORS[kind]
        x, y, r = int(t["x"]), int(t["y"]), int(t["radius"])
        ttl = int(t["ttl"])
        spawn = int(t["spawn_frame"])
        age = max(0, frame - spawn)
        # 剩余时间条：越短越暗的脉冲环
        ratio = max(0.0, min(1.0, (ttl - age) / float(ttl)))
        ring = int(r + 4 + round((1.0 - ratio) * 6))
        draw.ellipse([x - ring, y - ring, x + ring, y + ring], outline=outline, width=2)
        draw.ellipse([x - r, y - r, x + r, y + r], fill=fill, outline=(255, 255, 255), width=2)
        if kind == "bomb":
            draw.line([x - 14, y - 14, x + 14, y + 14], fill=(255, 255, 255), width=4)
            draw.line([x - 14, y + 14, x + 14, y - 14], fill=(255, 255, 255), width=4)
        elif kind == "gold":
            draw.text((x - 8, y - 12), "G", fill=(70, 50, 0), font=font_hud)
        else:
            draw.text((x - 6, y - 10), "N", fill=(8, 50, 80), font=font_hud)
        draw.text((x - 10, y + r + 6), f"#{int(t['id'])}", fill=MUTED, font=font_small)

    # 光标记
    tapped = snapshot.get("tapped")
    if tapped:
        tx, ty = int(tapped[0]), int(tapped[1])  # type: ignore[index]
        draw.ellipse([tx - 20, ty - 20, tx + 20, ty + 20], outline=(255, 255, 255), width=3)
        draw.line([tx - 28, ty, tx + 28, ty], fill=(255, 255, 255), width=2)
        draw.line([tx, ty - 28, tx, ty + 28], fill=(255, 255, 255), width=2)

    cursor = snapshot.get("cursor")
    if cursor:
        cx, cy = int(cursor[0]), int(cursor[1])  # type: ignore[index]
        draw.ellipse([cx - 6, cy - 6, cx + 6, cy + 6], fill=(255, 255, 255))

    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        img.save(out_path, format="PNG", compress_level=3)
    return img
