"""将一次运行的轨迹、评审、版本场景映射与汇总指标写入磁盘。"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from .config import Settings
from .game_scene import ScenarioRun
from .playtest_review import build_reviews


def _dump(path: Path, payload: Any) -> None:
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def percentile_p95(values: list[int]) -> float:
    """升序第 95 百分位（nearest-rank）。"""
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = math.ceil(0.95 * len(ordered))
    return float(ordered[max(0, rank - 1)])


def summarize_runs(version: str, settings: Settings, runs: list[ScenarioRun], errors: int) -> dict[str, Any]:
    intervals: list[int] = []
    total_frames = 0
    total_moves = 0
    total_score = 0
    scenario_rows: list[dict[str, Any]] = []
    outcomes: dict[str, int] = {}
    for run in runs:
        frames = run.trajectory["frames"]
        total_frames += len(frames)
        total_moves += run.moves
        total_score += run.score
        outcomes[run.outcome] = outcomes.get(run.outcome, 0) + 1
        for prev, cur in zip(frames, frames[1:]):
            intervals.append(int(cur["timestamp_ms"]) - int(prev["timestamp_ms"]))
        scenario_rows.append(
            {
                "name": run.scenario["name"],
                "title": run.scenario["title"],
                "outcome": run.outcome,
                "score": run.score,
                "target_score": run.target_score,
                "moves": run.moves,
                "max_moves": run.max_moves,
                "frame_count": len(frames),
                "trajectory_file": f"trajectory_{run.scenario['name']}.json",
            }
        )
    starts = len(runs) + errors
    return {
        "version": version,
        "settings": settings.as_dict(),
        "starts": starts,
        "errors": errors,
        "error_rate": (errors / starts) if starts else 0.0,
        "frame_interval_ms": settings.frame_interval_ms,
        "frame_interval_p95_ms": percentile_p95(intervals),
        "total_frames": total_frames,
        "total_moves": total_moves,
        "total_score": total_score,
        "outcomes": outcomes,
        "counts": {
            "projects": 1,
            "scenarios": len(runs),
            "reviews": len(runs) * 2,
        },
        "scenarios": scenario_rows,
    }


def write_evidence(
    out_dir: Path,
    version: str,
    settings: Settings,
    runs: list[ScenarioRun],
    errors: int = 0,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    for run in runs:
        _dump(out_dir / f"trajectory_{run.scenario['name']}.json", run.trajectory)

    reviews = build_reviews(version, runs)
    _dump(
        out_dir / "playtest_reviews.json",
        {"version": version, "review_count": len(reviews), "reviews": reviews},
    )

    scenario_rows = [
        {
            "name": run.scenario["name"],
            "title": run.scenario["title"],
            "trajectory_file": f"trajectory_{run.scenario['name']}.json",
            "review_ids": [f"rev-{run.scenario['name']}-tester-01", f"rev-{run.scenario['name']}-tester-02"],
        }
        for run in runs
    ]
    _dump(
        out_dir / "version_scenario_map.json",
        {
            "version": version,
            "project": "casual-game-b3",
            "scenarios": scenario_rows,
            "counts": {"projects": 1, "scenarios": len(runs), "reviews": len(reviews)},
        },
    )

    summary = summarize_runs(version, settings, runs, errors)
    _dump(out_dir / "run_summary.json", summary)
    return summary
