"""多人联机对局模拟与轨迹落盘。

默认路径（Netcode 可用）由 Unity 工程产生同样结构的日志；评审环境无 Unity 时，
按方案 §3 兜底：用本地多进程模拟多个 Player 实例并记录虚拟 ClientId。
模拟规则完全由 :class:`~sim.config.SimConfig` 与随机种子决定，可重复生成。
"""

from __future__ import annotations

import csv
import json
import multiprocessing
import os
import random
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .config import SimConfig

FRAME_FIELDS = [
    "match_id",
    "frame_no",
    "timestamp_ms",
    "scene_id",
    "player_id",
    "client_id",
    "pos_x",
    "pos_y",
    "anim_state",
]
INPUT_FIELDS = [
    "match_id",
    "timestamp_ms",
    "scene_id",
    "player_id",
    "client_id",
    "key",
    "event_type",
]


@dataclass(frozen=True)
class PlayerTask:
    seed: int
    match_no: int
    match_id: str
    player_index: int
    player_id: str
    client_id: int
    scenes: tuple[str, ...]
    frames_per_scene: int
    frame_interval_ms: int
    input_events_per_scene: int
    input_jitter_max_ms: int
    keys: tuple[str, ...]
    event_types: tuple[str, ...]


@dataclass(frozen=True)
class PlayerResult:
    match_no: int
    player_index: int
    player_id: str
    client_id: int
    score: int
    frames: list[tuple[Any, ...]]
    inputs: list[tuple[Any, ...]]


def _simulate_player(task: PlayerTask) -> PlayerResult:
    """单个 Player 实例（一个虚拟 Client）的帧记录、输入与得分。"""

    rng = random.Random(f"{task.seed}:{task.match_no}:{task.player_index}")
    frames: list[tuple[Any, ...]] = []
    inputs: list[tuple[Any, ...]] = []

    for scene_index, scene_id in enumerate(task.scenes):
        # 画面层逐帧状态：每幕一个确定性起点，按帧做有界随机游走。
        pos_x = round(rng.uniform(0.0, 100.0), 2)
        pos_y = round(rng.uniform(0.0, 100.0), 2)
        for local_frame in range(task.frames_per_scene):
            frame_no = scene_index * task.frames_per_scene + local_frame
            timestamp_ms = frame_no * task.frame_interval_ms
            dx = rng.uniform(-1.5, 1.5)
            dy = rng.uniform(-1.5, 1.5)
            pos_x = round(min(100.0, max(0.0, pos_x + dx)), 2)
            pos_y = round(min(100.0, max(0.0, pos_y + dy)), 2)
            anim_state = "run" if abs(dx) + abs(dy) >= 1.0 else "idle"
            frames.append(
                (
                    task.match_id,
                    frame_no,
                    timestamp_ms,
                    scene_id,
                    task.player_id,
                    task.client_id,
                    pos_x,
                    pos_y,
                    anim_state,
                )
            )

        # 输入事件落在幕内中间帧附近，时间戳偏移 <= input_jitter_max_ms。
        safe_start = min(2, task.frames_per_scene - 1)
        safe_stop = max(safe_start + 1, task.frames_per_scene - 2)
        candidates = list(range(safe_start, safe_stop))
        count = min(task.input_events_per_scene, len(candidates))
        chosen = sorted(rng.sample(candidates, count))
        for local_frame in chosen:
            frame_no = scene_index * task.frames_per_scene + local_frame
            base_ts = frame_no * task.frame_interval_ms
            jitter = rng.randint(
                -task.input_jitter_max_ms, task.input_jitter_max_ms
            )
            inputs.append(
                (
                    task.match_id,
                    base_ts + jitter,
                    scene_id,
                    task.player_id,
                    task.client_id,
                    rng.choice(task.keys),
                    rng.choice(task.event_types),
                )
            )

    score = rng.randint(0, 20)
    return PlayerResult(
        match_no=task.match_no,
        player_index=task.player_index,
        player_id=task.player_id,
        client_id=task.client_id,
        score=score,
        frames=frames,
        inputs=inputs,
    )


def _build_tasks(config: SimConfig) -> list[PlayerTask]:
    tasks: list[PlayerTask] = []
    for match_no in range(1, config.matches + 1):
        match_id = f"M-{match_no:04d}"
        for player_index in range(1, config.players + 1):
            tasks.append(
                PlayerTask(
                    seed=config.seed,
                    match_no=match_no,
                    match_id=match_id,
                    player_index=player_index,
                    player_id=f"player-{player_index}",
                    client_id=1000 + match_no * 10 + player_index,
                    scenes=config.scenes,
                    frames_per_scene=config.frames_per_scene,
                    frame_interval_ms=config.frame_interval_ms,
                    input_events_per_scene=config.input_events_per_scene,
                    input_jitter_max_ms=config.input_jitter_max_ms,
                    keys=config.keys,
                    event_types=config.event_types,
                )
            )
    return tasks


def _map_tasks(tasks: list[PlayerTask], workers: int) -> list[PlayerResult]:
    """每个 Player 实例在独立进程里运行（多进程模拟多个 Client）。"""

    if not tasks:
        return []
    if workers <= 1 or len(tasks) == 1:
        return [_simulate_player(task) for task in tasks]
    mp_context = multiprocessing.get_context("fork")
    pool_size = min(len(tasks), max(1, workers))
    with mp_context.Pool(processes=pool_size) as pool:
        return pool.map(_simulate_player, tasks)


def _write_csv(path: Path, fields: list[str], rows: list[tuple[Any, ...]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(fields)
        writer.writerows(rows)


def run_simulation(config: SimConfig, output_dir: Path) -> dict[str, Any]:
    """运行全量对局并把三要素写入 ``output_dir``。"""

    config.validate()
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    workers = int(os.environ.get("B3_WORKERS", "0")) or config.players
    results = _map_tasks(_build_tasks(config), workers=workers)
    results.sort(key=lambda item: (item.match_no, item.player_index))

    frames: list[tuple[Any, ...]] = []
    inputs: list[tuple[Any, ...]] = []
    by_match: dict[int, list[PlayerResult]] = {}
    for item in results:
        frames.extend(item.frames)
        inputs.extend(item.inputs)
        by_match.setdefault(item.match_no, []).append(item)

    _write_csv(output_dir / "frame_log.csv", FRAME_FIELDS, frames)
    _write_csv(output_dir / "input_log.csv", INPUT_FIELDS, inputs)

    match_results: list[dict[str, Any]] = []
    for match_no in sorted(by_match):
        players = sorted(by_match[match_no], key=lambda item: item.player_index)
        # 最高分获胜；同分取 player_index 最小者，保证确定性。
        winner = max(players, key=lambda item: (item.score, -item.player_index))
        match_results.append(
            {
                "match_id": f"M-{match_no:04d}",
                "match_no": match_no,
                "scene_ids": list(config.scenes),
                "players": [
                    {
                        "player_id": item.player_id,
                        "client_id": item.client_id,
                        "score": item.score,
                    }
                    for item in players
                ],
                "winner": winner.player_id,
                "winner_client_id": winner.client_id,
                "score": winner.score,
                "duration_ms": config.duration_ms,
                "version": config.version,
                "result_status": "completed",
            }
        )

    payload = {
        "schema": "b3.result_log.v1",
        "version": config.version,
        "seed": config.seed,
        "results": match_results,
    }
    (output_dir / "result_log.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    return {
        "matches": len(match_results),
        "players_per_match": config.players,
        "scenes": len(config.scenes),
        "frames": len(frames),
        "inputs": len(inputs),
        "version": config.version,
        "seed": config.seed,
        "config": asdict(config),
    }
