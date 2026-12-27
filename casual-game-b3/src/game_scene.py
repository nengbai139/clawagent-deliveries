"""场景状态机与关卡装载：启动 → 游戏 → 结束 → 退出。"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .board_controller import BoardController
from .config import PROJECT_ROOT, Settings
from .input_recorder import InputRecorder
from .match_resolver import MatchResolver, Pos

STATE_SEQUENCE = ("launch", "playing", "result", "exit")


class ScenarioConfigError(ValueError):
    pass


def load_scenarios(path: Path | None = None) -> list[dict[str, Any]]:
    source = PROJECT_ROOT / "assets" / "levels.json" if path is None else path
    data = json.loads(source.read_text(encoding="utf-8"))
    levels = data.get("levels")
    if not isinstance(levels, list) or not levels:
        raise ScenarioConfigError("levels.json 缺少非空 levels 列表")
    required = {"name", "title", "description", "seed_offset", "max_moves", "target_score"}
    for item in levels:
        missing = required - set(item)
        if missing:
            raise ScenarioConfigError(f"关卡 {item.get('name', '?')} 缺少字段: {sorted(missing)}")
    return levels


@dataclass
class ScenarioRun:
    scenario: dict[str, Any]
    trajectory: dict[str, Any]
    moves: int
    score: int
    outcome: str
    target_score: int
    max_moves: int


def choose_move(
    controller: BoardController, resolver: MatchResolver
) -> tuple[Pos, Pos] | None:
    """确定性贪心：优先选立即消除块数最多的可行步；并列按扫描顺序取首个。"""
    best: tuple[Pos, Pos] | None = None
    best_count = -1
    for a, b in controller.find_valid_moves():
        ra, ca = a
        rb, cb = b
        probe = controller.snapshot()
        probe[ra][ca], probe[rb][cb] = probe[rb][cb], probe[ra][ca]
        count = len(resolver.find_matches(probe))
        if count > best_count:
            best_count = count
            best = (a, b)
    return best


class GameScene:
    def __init__(self, settings: Settings, version: str, scenarios: list[dict[str, Any]] | None = None):
        self.settings = settings
        self.version = version
        self.scenarios = load_scenarios() if scenarios is None else scenarios
        self.resolver = MatchResolver()

    def get_scenario(self, name: str) -> dict[str, Any]:
        for scenario in self.scenarios:
            if scenario["name"] == name:
                return scenario
        raise ScenarioConfigError(f"未知场景: {name}")

    def run_scenario(self, scenario: dict[str, Any]) -> ScenarioRun:
        if scenario["name"] not in {s["name"] for s in self.scenarios}:
            raise ScenarioConfigError(f"场景未注册: {scenario['name']}")
        rng = random.Random(self.settings.base_seed + int(scenario["seed_offset"]))
        controller = BoardController(
            board_size=self.settings.board_size,
            color_count=self.settings.color_count,
            rng=rng,
        )
        recorder = InputRecorder(
            version=self.version,
            scenario=scenario["name"],
            frame_interval_ms=self.settings.frame_interval_ms,
        )
        recorder.record_state(
            "launch",
            controller.snapshot(),
            {"event": "scene_loaded", "title": scenario["title"]},
        )
        recorder.record_state(
            "playing",
            controller.snapshot(),
            {
                "event": "moves_started",
                "max_moves": scenario["max_moves"],
                "target_score": scenario["target_score"],
            },
        )

        score = 0
        moves = 0
        max_moves = int(scenario["max_moves"])
        target_score = int(scenario["target_score"])
        while moves < max_moves and score < target_score:
            move = choose_move(controller, self.resolver)
            if move is None:
                break
            (r1, c1), (r2, c2) = move
            screen_before = controller.snapshot()
            if not controller.swap(r1, c1, r2, c2):
                raise RuntimeError("choose_move 返回了不可交换的步")
            resolved = self.resolver.resolve(
                controller.board, rng, self.settings.color_count
            )
            moves += 1
            score += resolved.score
            recorder.record_operation(
                state="playing",
                action={
                    "type": "swap",
                    "from": [r1, c1],
                    "to": [r2, c2],
                    "move_index": moves,
                },
                screen_before=screen_before,
                screen_after=controller.snapshot(),
                result={
                    "accepted": True,
                    "cleared": resolved.cleared,
                    "score_delta": resolved.score,
                    "score_total": score,
                    "cascades": resolved.cascades,
                    "steps": resolved.steps,
                },
            )

        won = score >= target_score
        outcome = "win" if won else "lose"
        recorder.record_state(
            "result",
            controller.snapshot(),
            {
                "event": "scenario_finished",
                "outcome": outcome,
                "score": score,
                "moves": moves,
                "max_moves": max_moves,
                "target_score": target_score,
            },
        )
        recorder.record_state(
            "exit",
            controller.snapshot(),
            {"event": "scenario_closed", "outcome": outcome},
        )
        return ScenarioRun(
            scenario=scenario,
            trajectory=recorder.to_dict(),
            moves=moves,
            score=score,
            outcome=outcome,
            target_score=target_score,
            max_moves=max_moves,
        )
