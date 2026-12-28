"""可运行工程与确定性引擎测试（纯标准库，无 Pillow/Unity 依赖）."""

from __future__ import annotations

from pathlib import Path

from casual_expert_game.engine import game as game_mod
from casual_expert_game.engine.autoplay import play_session
from casual_expert_game.engine.game import (
    SCENE_ID,
    TIME_MS,
    TOTAL_FRAMES,
    TARGET_SCORE_GOAL,
    VERSION,
    run_replay,
)

ROOT = Path(__file__).resolve().parents[2]


def test_headless_game_runs_600_frames_and_clears():
    events, result = play_session(seed=20261228, session_id="session_01")
    moves = [e for e in events if e["event"] == "move"]
    taps = [e for e in events if e["event"] == "tap"]
    assert result.total_frames == TOTAL_FRAMES == 600
    assert result.time_ms == TIME_MS == 60000
    assert result.frame_rate_hz == 10
    assert result.version == VERSION == "1.0.0"
    assert result.scene_id == SCENE_ID == "scene_01"
    assert result.result == "cleared"
    assert result.lives_left > 0
    assert result.score >= TARGET_SCORE_GOAL
    assert len(moves) == 600
    assert {m["frame"] for m in moves} == set(range(600))
    assert len(taps) == result.taps_count
    assert result.targets_hit == len(taps)


def test_replay_from_input_log_matches_result():
    events, result = play_session(seed=20261228, session_id="session_01")
    replayed = run_replay(result.seed, events, session_id=result.session_id)
    assert replayed.to_dict() == result.to_dict()
    # 只改一个 tap 坐标，重放结果应不同（证明结算确实由操作日志决定）
    mutated = [dict(e) for e in events]
    for ev in mutated:
        if ev["event"] == "tap":
            ev["x"] = (int(ev["x"]) + 400) % game_mod.WIDTH
            ev["y"] = (int(ev["y"]) + 300) % game_mod.HEIGHT
            break
    changed = run_replay(result.seed, mutated, session_id=result.session_id)
    assert changed.score != result.score or changed.targets_hit != result.targets_hit


def test_game_is_deterministic_across_runs():
    events1, result1 = play_session(seed=20261228, session_id="session_01")
    events2, result2 = play_session(seed=20261228, session_id="session_01")
    assert events1 == events2
    assert result1.to_dict() == result2.to_dict()


def test_unity_project_files_pinned_and_mirror_contract():
    gm = ROOT / "casual_expert_game/Assets/Scripts/GameManager.cs"
    sc = ROOT / "casual_expert_game/Assets/Scripts/ScoreCounter.cs"
    pv = ROOT / "casual_expert_game/ProjectSettings/ProjectVersion.txt"
    entry = ROOT / "casual_expert_game/run_game.py"
    for path in (gm, sc, pv, entry):
        assert path.is_file(), path
    gm_text = gm.read_text(encoding="utf-8")
    for token in (
        'Version = "1.0.0"',
        'SceneId = "scene_01"',
        "TotalFrames = 600",
        "FrameRateHz = 10",
        "TargetScoreGoal = 700",
        "TimeMs = TotalFrames * FrameMs",
    ):
        assert token in gm_text, token
    sc_text = sc.read_text(encoding="utf-8")
    for token in ("session_id", "score", "time_ms", "version", "scene_id", "result"):
        assert token in sc_text, token
    assert "m_EditorVersion: 2022.3" in pv.read_text(encoding="utf-8")
