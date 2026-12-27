#!/usr/bin/env python3
"""确定性生成 3 份虚构试玩轨迹（格式与 TrajectoryRecorder.cs 输出一致）。

用法（在仓库根目录）：
    python relic-guardian/tools/generate_trajectories.py

每份 CSV 列：timestamp_ms,frame_no,input_key,result,version,scene
- timestamp_ms 严格递增（相邻 33ms，约 30Hz 采样）
- frame_no 严格递增（相邻 2 帧，60fps 下的画面帧号）
- input_key ∈ MoveLeft / MoveRight / Jump / Idle
- result ∈ success / fail / retry
"""

from __future__ import annotations

import argparse
import csv
import random
from pathlib import Path

HEADER = ["timestamp_ms", "frame_no", "input_key", "result", "version", "scene"]
INPUT_ALPHABET = ["Idle", "MoveRight", "MoveRight", "Jump", "MoveLeft", "Idle", "MoveRight"]

SESSIONS = [
    {
        "file": "session_01.csv",
        "seed": 16651,
        "base_timestamp_ms": 1764547200000,
        "version": "v0.5.0",
        "segments": [("Level1", 24), ("Level2", 16)],
    },
    {
        "file": "session_02.csv",
        "seed": 16652,
        "base_timestamp_ms": 1764550800000,
        "version": "v0.5.0",
        "segments": [("Level3", 30), ("Level4", 16)],
    },
    {
        "file": "session_03.csv",
        "seed": 16653,
        "base_timestamp_ms": 1764554400000,
        "version": "v0.6.0",
        "segments": [("Level4", 12), ("Level5", 34)],
    },
]


def build_rows(session: dict) -> list[list[object]]:
    rng = random.Random(session["seed"])
    rows: list[list[object]] = []
    timestamp_ms = int(session["base_timestamp_ms"])
    frame_no = 120
    for scene, count in session["segments"]:
        segment_results = ["success"] * count
        if count >= 12:
            fail_index = 8
            segment_results[fail_index] = "fail"
            segment_results[fail_index + 1] = "retry"
        for index in range(count):
            input_key = INPUT_ALPHABET[rng.randrange(len(INPUT_ALPHABET))]
            result = segment_results[index]
            rows.append([timestamp_ms, frame_no, input_key, result, session["version"], scene])
            timestamp_ms += 33
            frame_no += 2
    return rows


def generate_all(trajectory_dir: Path) -> list[Path]:
    trajectory_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for session in SESSIONS:
        target = trajectory_dir / session["file"]
        with target.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(HEADER)
            writer.writerows(build_rows(session))
        written.append(target)
    return written


def main() -> int:
    parser = argparse.ArgumentParser(description="生成虚构试玩轨迹 CSV")
    parser.add_argument(
        "--out",
        default=str(Path(__file__).resolve().parents[1] / "Trajectories"),
        help="Trajectories 目录（默认：relic-guardian/Trajectories）",
    )
    args = parser.parse_args()
    written = generate_all(Path(args.out))
    for path in written:
        row_count = sum(1 for _ in path.open(encoding="utf-8")) - 1
        print(f"generated {path.name}: {row_count} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
