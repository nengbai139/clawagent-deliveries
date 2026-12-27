"""可选 Pygame 窗口渲染器；headless 环境不导入 pygame。

核心玩法与录制逻辑不依赖本模块，缺少 pygame / 显示服务器时由 main 自动回退 headless。
"""

from __future__ import annotations

import json
import os
import random
from typing import Any

from .config import PROJECT_ROOT, Settings
from .game_scene import ScenarioRun
from .input_recorder import InputRecorder
from .match_resolver import MatchResolver
from .board_controller import BoardController


def pygame_available() -> bool:
    try:
        import pygame  # noqa: F401
    except Exception:
        return False
    return True


def display_available() -> bool:
    if os.name == "nt" or os.name == "posix" and os.uname().sysname == "Darwin":
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def _load_tileset() -> dict[str, Any]:
    return json.loads((PROJECT_ROOT / "assets" / "tileset.json").read_text(encoding="utf-8"))


def _hex_to_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return (int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16))


def play_interactive(settings: Settings, version: str, scenarios: list[dict[str, Any]]) -> list[ScenarioRun]:
    """打开窗口手动游玩所有选中场景，并产生与 headless 同格式的轨迹。"""
    import pygame

    tileset = _load_tileset()
    palette = [_hex_to_rgb(tile["color"]) for tile in tileset["tiles"]]
    background = _hex_to_rgb(tileset["background"])
    tile_size = int(tileset["tile_size_px"])
    board_px = settings.board_size * tile_size
    header_px = tile_size
    width = board_px
    height = board_px + header_px

    pygame.init()
    screen = pygame.display.set_mode((width, height))
    pygame.display.set_caption(f"B3 Match v{version}")
    font = pygame.font.SysFont(None, max(16, tile_size // 2))
    clock = pygame.time.Clock()
    resolver = MatchResolver()
    runs: list[ScenarioRun] = []

    for scenario in scenarios:
        rng = random.Random(settings.base_seed + int(scenario["seed_offset"]))
        controller = BoardController(settings.board_size, settings.color_count, rng)
        recorder = InputRecorder(version, scenario["name"], settings.frame_interval_ms)
        recorder.record_state("launch", controller.snapshot(), {"event": "scene_loaded", "title": scenario["title"]})
        recorder.record_state(
            "playing",
            controller.snapshot(),
            {"event": "moves_started", "max_moves": scenario["max_moves"], "target_score": scenario["target_score"]},
        )
        score = 0
        moves = 0
        selected: tuple[int, int] | None = None
        quit_requested = False
        finished = False
        outcome = "lose"

        while not finished:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    quit_requested = True
                    finished = True
                    outcome = "aborted"
                elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    quit_requested = True
                    finished = True
                    outcome = "aborted"
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    x, y = event.pos
                    if y < header_px:
                        continue
                    cell = ((y - header_px) // tile_size, x // tile_size)
                    if selected is None:
                        selected = cell
                    elif selected == cell:
                        selected = None
                    else:
                        r1, c1 = selected
                        r2, c2 = cell
                        if abs(r1 - r2) + abs(c1 - c2) == 1:
                            before = controller.snapshot()
                            if controller.swap(r1, c1, r2, c2):
                                resolved = resolver.resolve(controller.board, rng, settings.color_count)
                                score += resolved.score
                                moves += 1
                                recorder.record_operation(
                                    "playing",
                                    {"type": "swap", "from": [r1, c1], "to": [r2, c2], "move_index": moves},
                                    before,
                                    controller.snapshot(),
                                    {
                                        "accepted": True,
                                        "cleared": resolved.cleared,
                                        "score_delta": resolved.score,
                                        "score_total": score,
                                        "cascades": resolved.cascades,
                                        "steps": resolved.steps,
                                    },
                                )
                            selected = None
                        else:
                            selected = cell

            if moves >= int(scenario["max_moves"]) or score >= int(scenario["target_score"]):
                outcome = "win" if score >= int(scenario["target_score"]) else "lose"
                finished = True

            screen.fill(background)
            header_text = f"{scenario['title']}  score={score}/{scenario['target_score']}  moves={moves}/{scenario['max_moves']}"
            screen.blit(font.render(header_text, True, (255, 255, 255)), (6, max(4, (header_px - font.get_height()) // 2)))
            for r in range(settings.board_size):
                for c in range(settings.board_size):
                    value = controller.board[r][c]
                    rect = pygame.Rect(c * tile_size, header_px + r * tile_size, tile_size - 2, tile_size - 2)
                    color = palette[int(value) % len(palette)]
                    pygame.draw.rect(screen, color, rect, border_radius=6)
                    if selected == (r, c):
                        pygame.draw.rect(screen, (255, 255, 255), rect, width=3, border_radius=6)
            pygame.display.flip()
            clock.tick(30)
            if quit_requested:
                break

        if outcome != "aborted":
            recorder.record_state(
                "result",
                controller.snapshot(),
                {
                    "event": "scenario_finished",
                    "outcome": outcome,
                    "score": score,
                    "moves": moves,
                    "max_moves": int(scenario["max_moves"]),
                    "target_score": int(scenario["target_score"]),
                },
            )
            recorder.record_state("exit", controller.snapshot(), {"event": "scenario_closed", "outcome": outcome})
        runs.append(
            ScenarioRun(
                scenario=scenario,
                trajectory=recorder.to_dict(),
                moves=moves,
                score=score,
                outcome=outcome,
                target_score=int(scenario["target_score"]),
                max_moves=int(scenario["max_moves"]),
            )
        )
        if quit_requested:
            break
        pygame.time.wait(800)

    pygame.quit()
    return runs
