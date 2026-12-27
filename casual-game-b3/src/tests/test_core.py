"""核心玩法、配置与可复现性测试。"""

from __future__ import annotations

import ast
import os
import random
import subprocess
import sys
from pathlib import Path

import pytest

from src.board_controller import BoardController
from src.config import DEFAULTS, ConfigError, PROJECT_ROOT, load_settings
from src.game_scene import GameScene, load_scenarios
from src.match_resolver import MatchResolver
from src.version import VERSION

ROOT = Path(__file__).resolve().parents[2]


def _adjacent_pairs(size: int) -> list[tuple[tuple[int, int], tuple[int, int]]]:
    pairs = []
    for r in range(size):
        for c in range(size):
            if c + 1 < size:
                pairs.append(((r, c), (r, c + 1)))
            if r + 1 < size:
                pairs.append(((r, c), (r + 1, c)))
    return pairs


def test_board_initial_board_has_no_matches_and_has_valid_move():
    for size in (5, 8):
        for seed in range(20):
            controller = BoardController(size, 5, random.Random(seed))
            board = controller.board
            assert len(board) == size
            assert all(len(row) == size for row in board)
            assert all(0 <= value < 5 for row in board for value in row)
            assert MatchResolver.find_matches(board) == set()
            assert len(controller.find_valid_moves()) > 0
            snapshot = controller.snapshot()
            snapshot[0][0] = 999
            assert controller.board[0][0] != 999


def test_board_swap_rejects_non_adjacent_and_reverts_invalid():
    controller = BoardController(8, 5, random.Random(11))
    valid = {
        tuple(sorted((a, b))) for a, b in controller.find_valid_moves()
    }
    invalid_pair = next(
        pair for pair in _adjacent_pairs(8) if tuple(sorted(pair)) not in valid
    )
    before = controller.snapshot()
    assert controller.swap(*invalid_pair[0], *invalid_pair[1]) is False
    assert controller.snapshot() == before

    assert controller.swap(0, 0, 2, 0) is False
    assert controller.swap(-1, 0, 0, 0) is False

    valid_pair = next(iter(valid))
    (ra, ca), (rb, cb) = valid_pair
    assert controller.swap(ra, ca, rb, cb) is True
    assert MatchResolver.has_match(controller.board)
    assert controller.snapshot() != before


def test_match_resolver_detects_horizontal_and_vertical_runs():
    horizontal = [
        [0, 0, 0, 1],
        [1, 2, 3, 4],
        [2, 3, 4, 1],
        [3, 4, 1, 2],
    ]
    assert MatchResolver.find_matches(horizontal) == {(0, 0), (0, 1), (0, 2)}

    vertical = [
        [0, 1, 2, 3],
        [0, 2, 3, 4],
        [0, 3, 4, 1],
        [1, 4, 1, 2],
    ]
    assert MatchResolver.find_matches(vertical) == {(0, 0), (1, 0), (2, 0)}

    no_match = [
        [0, 1, 0, 1],
        [1, 0, 1, 0],
        [0, 1, 0, 1],
        [1, 0, 1, 0],
    ]
    assert MatchResolver.find_matches(no_match) == set()


class _StubRng:
    """按脚本顺序返回补块颜色，用于验证确定性连锁。"""

    def __init__(self, values: list[int]):
        self.values = list(values)
        self.index = 0

    def randrange(self, n: int) -> int:
        value = self.values[self.index] if self.index < len(self.values) else 4
        self.index += 1
        return value % n


def test_match_resolver_resolves_cascade_and_refills():
    board = [
        [5, 1, 2],
        [5, 2, 1],
        [3, 3, 3],
        [4, 1, 2],
    ]
    resolver = MatchResolver()
    result = resolver.resolve(board, _StubRng([5, 0, 0, 1, 2, 3]), color_count=10)
    assert result.cascades == 2
    assert result.cleared == 6
    assert result.score == 90  # 10*3*1 + 10*3*2
    assert len(result.steps) == 2
    assert result.steps[0]["cascade"] == 1
    assert result.steps[0]["cleared_count"] == 3
    assert result.steps[1]["cascade"] == 2
    assert all(value is not None for row in board for value in row)
    assert MatchResolver.find_matches(board) == set()


def test_config_env_overrides_and_rejects_invalid():
    defaults = load_settings({})
    assert defaults.board_size == DEFAULTS["B3_BOARD_SIZE"] == 8
    assert defaults.color_count == DEFAULTS["B3_COLOR_COUNT"] == 5
    assert defaults.base_seed == DEFAULTS["B3_BASE_SEED"] == 20261227
    assert defaults.frame_interval_ms == DEFAULTS["B3_FRAME_INTERVAL_MS"] == 100
    assert defaults.evidence_dir == PROJECT_ROOT / "evidence"

    custom = load_settings(
        {
            "B3_BOARD_SIZE": "6",
            "B3_COLOR_COUNT": "4",
            "B3_BASE_SEED": "7",
            "B3_FRAME_INTERVAL_MS": "50",
            "B3_EVIDENCE_DIR": "tmp_out",
        }
    )
    assert custom.board_size == 6
    assert custom.color_count == 4
    assert custom.base_seed == 7
    assert custom.frame_interval_ms == 50
    assert custom.evidence_dir == PROJECT_ROOT / "tmp_out"

    for bad in (
        {"B3_BOARD_SIZE": "abc"},
        {"B3_BOARD_SIZE": "2"},
        {"B3_FRAME_INTERVAL_MS": "0"},
        {"B3_COLOR_COUNT": "1"},
    ):
        with pytest.raises(ConfigError):
            load_settings(bad)


def test_board_dimensions_are_config_driven_not_hardcoded():
    # 1) AST 扫描：除 config.py 外，游戏逻辑模块不得出现默认棋盘尺寸字面量 8
    logical_modules = [
        "board_controller.py",
        "match_resolver.py",
        "game_scene.py",
        "input_recorder.py",
        "renderer.py",
        "playtest_review.py",
        "evidence_writer.py",
        "main.py",
        "version.py",
    ]
    offenders: list[str] = []
    for name in logical_modules:
        tree = ast.parse((ROOT / "src" / name).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, int)
                and not isinstance(node.value, bool)
                and node.value == 8
            ):
                offenders.append(f"{name}:{getattr(node, 'lineno', '?')}")
    assert offenders == []

    # 2) 行为验证：环境变量 B3_BOARD_SIZE=6 立刻驱动棋盘为 6×6
    settings = load_settings({"B3_BOARD_SIZE": "6"})
    scene = GameScene(settings, VERSION, load_scenarios())
    run = scene.run_scenario(scene.scenarios[0])
    screens = [frame["screen"] for frame in run.trajectory["frames"]]
    assert screens, "轨迹不能为空"
    for screen in screens:
        assert len(screen) == 6
        assert all(len(row) == 6 for row in screen)


def _run_headless(out_dir: Path, scenario: str = "all") -> subprocess.CompletedProcess[str]:
    env = {key: value for key, value in os.environ.items() if not key.startswith("B3_")}
    return subprocess.run(
        [
            sys.executable,
            "main.py",
            "--headless",
            "--scenario",
            scenario,
            "--evidence-out",
            str(out_dir),
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_headless_run_is_byte_reproducible(tmp_path):
    first = tmp_path / "run1"
    second = tmp_path / "run2"
    proc1 = _run_headless(first)
    proc2 = _run_headless(second)
    assert proc1.returncode == 0, proc1.stderr
    assert proc2.returncode == 0, proc2.stderr
    files1 = sorted(p.name for p in first.iterdir())
    files2 = sorted(p.name for p in second.iterdir())
    assert files1 == files2
    assert len(files1) == 6
    for name in files1:
        assert (first / name).read_bytes() == (second / name).read_bytes(), name
