#!/usr/bin/env python3
"""轨迹对齐与版本可查校验。

校验内容：
1. 三要素（frame_log / input_log / result_log）字段齐全且相互引用一致；
2. 每条输入事件按 (match_id, scene_id, player_id) 归并到最近帧，
   对齐误差 <= align_tolerance_ms（默认取自 meta/seed.json，可用
   ``--tolerance-ms`` 或环境变量 ``B3_ALIGN_TOLERANCE_MS`` 覆盖）；
3. result_log.json 中每条对局的 version 在 meta/version_history.md 可查。

退出码：0 = ALIGN_OK；1 = 校验失败（ALIGN_FAIL / VERSION_MISSING / SCHEMA_ERROR / REFERENCE_ERROR）。
"""

from __future__ import annotations

import argparse
import bisect
import csv
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

FRAME_FIELDS = (
    "match_id",
    "frame_no",
    "timestamp_ms",
    "scene_id",
    "player_id",
    "client_id",
    "pos_x",
    "pos_y",
    "anim_state",
)
INPUT_FIELDS = (
    "match_id",
    "timestamp_ms",
    "scene_id",
    "player_id",
    "client_id",
    "key",
    "event_type",
)
RESULT_FIELDS = (
    "match_id",
    "winner",
    "score",
    "duration_ms",
    "version",
)
VERSION_ROW_RE = re.compile(r"^\|\s*(v\d+(?:\.\d+)*)\s*\|", re.MULTILINE)
PACKAGE_ROOT = Path(__file__).resolve().parents[1]


class CheckError(Exception):
    """校验失败并带输出标记。"""

    def __init__(self, tag: str, message: str) -> None:
        super().__init__(message)
        self.tag = tag
        self.message = message


def load_default_tolerance(config_path: str | None = None) -> int:
    path = (
        Path(config_path)
        if config_path
        else PACKAGE_ROOT / "meta" / "seed.json"
    )
    raw = json.loads(path.read_text(encoding="utf-8"))
    return int(raw["align_tolerance_ms"])


def parse_versions(path: Path) -> set[str]:
    text = path.read_text(encoding="utf-8")
    return set(VERSION_ROW_RE.findall(text))


def _read_csv(path: Path, required: tuple[str, ...]) -> list[dict[str, str]]:
    if not path.exists():
        raise CheckError("SCHEMA_ERROR", f"missing file: {path.name}")
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise CheckError("SCHEMA_ERROR", f"empty csv: {path.name}")
        missing = [field for field in required if field not in reader.fieldnames]
        if missing:
            raise CheckError(
                "SCHEMA_ERROR",
                f"{path.name} missing columns: {','.join(missing)}",
            )
        rows = list(reader)
    return rows


def _load_results(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise CheckError("SCHEMA_ERROR", f"missing file: {path.name}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    results = payload.get("results") if isinstance(payload, dict) else None
    if not isinstance(results, list) or not results:
        raise CheckError("SCHEMA_ERROR", "result_log.json results is empty")
    for index, item in enumerate(results):
        if not isinstance(item, dict):
            raise CheckError("SCHEMA_ERROR", f"result[{index}] is not an object")
        missing = [field for field in RESULT_FIELDS if field not in item]
        if missing:
            raise CheckError(
                "SCHEMA_ERROR",
                f"result[{index}] missing fields: {','.join(missing)}",
            )
    return results


def _nearest_frame_error(sorted_timestamps: list[int], timestamp: int) -> int:
    pos = bisect.bisect_left(sorted_timestamps, timestamp)
    candidates: list[int] = []
    if pos < len(sorted_timestamps):
        candidates.append(sorted_timestamps[pos])
    if pos > 0:
        candidates.append(sorted_timestamps[pos - 1])
    if not candidates:
        raise CheckError("REFERENCE_ERROR", "no frame timestamp to align")
    return min(abs(timestamp - value) for value in candidates)


def check(
    trajectory_dir: Path,
    version_history: Path,
    tolerance_ms: int,
) -> dict[str, Any]:
    frames = _read_csv(trajectory_dir / "frame_log.csv", FRAME_FIELDS)
    inputs = _read_csv(trajectory_dir / "input_log.csv", INPUT_FIELDS)
    results = _load_results(trajectory_dir / "result_log.json")

    if not frames:
        raise CheckError("SCHEMA_ERROR", "frame_log.csv has no data rows")
    if not inputs:
        raise CheckError("SCHEMA_ERROR", "input_log.csv has no data rows")

    versions = parse_versions(version_history)
    if not versions:
        raise CheckError("SCHEMA_ERROR", "version_history.md has no versions")

    missing_versions = [
        (item["match_id"], item["version"])
        for item in results
        if item["version"] not in versions
    ]
    if missing_versions:
        details = "; ".join(
            f"match_id={match_id} version={version}"
            for match_id, version in missing_versions
        )
        raise CheckError("VERSION_MISSING", details)

    result_ids = {str(item["match_id"]) for item in results}
    frame_match_ids = {row["match_id"] for row in frames}
    input_match_ids = {row["match_id"] for row in inputs}
    unknown_frames = sorted(frame_match_ids - result_ids)
    unknown_inputs = sorted(input_match_ids - result_ids)
    if unknown_frames or unknown_inputs:
        raise CheckError(
            "REFERENCE_ERROR",
            f"unknown match ids: frames={unknown_frames} inputs={unknown_inputs}",
        )
    missing_frame_matches = sorted(result_ids - frame_match_ids)
    if missing_frame_matches:
        raise CheckError(
            "REFERENCE_ERROR",
            f"matches without frames: {missing_frame_matches}",
        )

    frame_index: dict[tuple[str, str, str], list[int]] = {}
    for row in frames:
        try:
            timestamp = int(row["timestamp_ms"])
        except (TypeError, ValueError) as exc:
            raise CheckError("SCHEMA_ERROR", "frame_log.csv invalid timestamp_ms") from exc
        key = (row["match_id"], row["scene_id"], row["player_id"])
        frame_index.setdefault(key, []).append(timestamp)
    for values in frame_index.values():
        values.sort()

    max_error_ms = 0
    worst_event: tuple[str, str, str, int, int] | None = None
    for row in inputs:
        try:
            timestamp = int(row["timestamp_ms"])
        except (TypeError, ValueError) as exc:
            raise CheckError("SCHEMA_ERROR", "input_log.csv invalid timestamp_ms") from exc
        key = (row["match_id"], row["scene_id"], row["player_id"])
        timestamps = frame_index.get(key)
        if not timestamps:
            raise CheckError(
                "REFERENCE_ERROR",
                f"no frame group for input {key}",
            )
        error = _nearest_frame_error(timestamps, timestamp)
        if error > max_error_ms:
            max_error_ms = error
            worst_event = (*key, timestamp, error)
        if error > tolerance_ms:
            raise CheckError(
                "ALIGN_FAIL",
                "match_id={} scene_id={} player_id={} timestamp_ms={} "
                "nearest_frame_error_ms={} tolerance_ms={}".format(
                    key[0], key[1], key[2], timestamp, error, tolerance_ms
                ),
            )

    return {
        "max_error_ms": max_error_ms,
        "tolerance_ms": tolerance_ms,
        "frames": len(frames),
        "inputs": len(inputs),
        "matches": len(results),
        "worst_event": worst_event,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="B3 轨迹对齐校验")
    default_dir = Path(__file__).resolve().parent
    parser.add_argument(
        "--trajectory-dir",
        default=os.environ.get("B3_TRAJECTORY_DIR") or str(default_dir),
        help="轨迹与结果文件目录",
    )
    parser.add_argument(
        "--version-history",
        default=None,
        help="version_history.md 路径（默认 trajectory 同级的 meta/version_history.md）",
    )
    parser.add_argument(
        "--tolerance-ms",
        type=int,
        default=None,
        help="对齐误差阈值（默认 seed.json / 环境变量 B3_ALIGN_TOLERANCE_MS）",
    )
    args = parser.parse_args(argv)

    trajectory_dir = Path(args.trajectory_dir)
    version_history = (
        Path(args.version_history)
        if args.version_history
        else PACKAGE_ROOT / "meta" / "version_history.md"
    )

    env_tol = os.environ.get("B3_ALIGN_TOLERANCE_MS")
    if args.tolerance_ms is not None:
        tolerance_ms = args.tolerance_ms
    elif env_tol:
        tolerance_ms = int(env_tol)
    else:
        tolerance_ms = load_default_tolerance()

    try:
        summary = check(trajectory_dir, version_history, tolerance_ms)
    except CheckError as exc:
        print(f"{exc.tag} {exc.message}")
        return 1

    print(
        f"ALIGN_OK max_error_ms={summary['max_error_ms']} "
        f"tolerance_ms={summary['tolerance_ms']} "
        f"frames={summary['frames']} inputs={summary['inputs']} "
        f"matches={summary['matches']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
