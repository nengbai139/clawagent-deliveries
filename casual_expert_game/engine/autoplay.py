"""确定性自动玩家：为轨迹录制生成可复现的 move/tap 输入序列.

策略（专家级）：
- 光标每帧最多移动 ``CURSOR_SPEED`` 像素，朝「最早过期的非炸弹目标」移动；
- 进入目标半径内即在该帧 tap；
- 对 ``id % 17 == 0`` 的目标故意不理会（模拟玩家走神），会自然产生漏点与扣命；
- 全程整数运算，不依赖浮点/系统时间/SDK 版本。
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .game import (
    FRAME_MS,
    FRAME_RATE_HZ,
    PLAYFIELD_X0,
    PLAYFIELD_X1,
    PLAYFIELD_Y0,
    PLAYFIELD_Y1,
    TOTAL_FRAMES,
    Game,
    GameResult,
    Target,
)

CURSOR_SPEED = 150  # 像素 / 帧
CURSOR_START = ((PLAYFIELD_X0 + PLAYFIELD_X1) // 2, (PLAYFIELD_Y0 + PLAYFIELD_Y1) // 2)
INATTENTION_MOD = 17


def _move_towards(cx: int, cy: int, tx: int, ty: int, speed: int) -> Tuple[int, int]:
    dx = tx - cx
    dy = ty - cy
    dist = math.isqrt(dx * dx + dy * dy)
    if dist == 0:
        return cx, cy
    step = min(speed, dist)
    nx = cx + (dx * step) // dist
    ny = cy + (dy * step) // dist
    return nx, ny


def _pick_target(game: Game) -> Optional[Target]:
    candidates = [
        t
        for t in game.active_targets()
        if t.kind != "bomb" and t.id % INATTENTION_MOD != 0
    ]
    if not candidates:
        return None
    candidates.sort(key=lambda t: (t.expires_at, t.id))
    return candidates[0]


def play_session(
    seed: int = 20261228,
    session_id: str = "session_01",
    total_frames: int = TOTAL_FRAMES,
    render_dir: Optional[Path] = None,
) -> Tuple[List[Dict[str, object]], GameResult]:
    """自动玩一整局；返回 input_log 事件列表与结算.

    给出 ``render_dir`` 时同步渲染 ``frame_%04d.png``。渲染只在录制时进行，
    重放（run_replay）不需要 Pillow。
    """
    game = Game(seed)
    cx, cy = CURSOR_START
    events: List[Dict[str, object]] = []
    taps_count = 0
    renderer = None
    if render_dir is not None:
        from .render import render_frame

        renderer = render_frame
        render_dir = Path(render_dir)
        render_dir.mkdir(parents=True, exist_ok=True)

    for frame in range(total_frames):
        game.begin_frame()
        chosen = _pick_target(game)
        tap_point: Optional[Tuple[int, int]] = None
        if chosen is not None:
            cx, cy = _move_towards(cx, cy, chosen.x, chosen.y, CURSOR_SPEED)
            dist_to_chosen = math.isqrt((cx - chosen.x) ** 2 + (cy - chosen.y) ** 2)
            if dist_to_chosen <= chosen.radius:
                tap_point = (cx, cy)
        events.append({"frame": frame, "event": "move", "x": cx, "y": cy})
        if tap_point is not None:
            events.append(
                {"frame": frame, "event": "tap", "x": tap_point[0], "y": tap_point[1]}
            )
            game.apply_tap(*tap_point)
            taps_count += 1
        if renderer is not None:
            snapshot = game.snapshot(cursor=(cx, cy), tapped=tap_point)
            renderer(snapshot, render_dir / f"frame_{frame:04d}.png")
        game.end_frame()

    result = game.final_result(session_id=session_id, taps_count=taps_count)
    # 时间口径固定为 total_frames * 每帧毫秒；引擎约定 total_frames == TOTAL_FRAMES
    if total_frames != TOTAL_FRAMES:
        result.time_ms = total_frames * FRAME_MS
        result.total_frames = total_frames
        result.frame_rate_hz = FRAME_RATE_HZ
    return events, result
