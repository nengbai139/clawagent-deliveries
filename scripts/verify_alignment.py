#!/usr/bin/env python3
"""轨迹三要素对齐校验（画面 frame_*.png / 操作 input_log.jsonl / 结果 run_result.json）.

对齐口径（与 STRUCTURE.md 一致）：
1. ``input_log.jsonl`` 的每一行必须含 ``frame,event,x,y``；每帧恰好 1 条
   ``move``（帧号 0..N-1 全覆盖），``tap`` 为同帧可选事件；
2. ``frame_%04d.png`` 的帧号集合必须与 0..N-1 完全一致（缺帧/多帧/多文件均失败）；
3. 每张 PNG 必须能被解析且为 1280×720；
4. ``run_result.json`` 的 ``session_id`` 必须等于会话目录名，``version=1.0.0``、
   ``scene_id=scene_01``、``time_ms == total_frames * 100``；
5. 用 ``seed`` + ``input_log.jsonl`` 的 tap 事件重放整局，结算字段须与
   ``run_result.json`` 完全一致（三要素可复算）。

用法（仓库根目录）：
    python scripts/verify_alignment.py --session session_01
"""

from __future__ import annotations

import argparse
import json
import re
import struct
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from casual_expert_game.engine.game import (  # noqa: E402
    FRAME_MS,
    FRAME_RATE_HZ,
    HEIGHT,
    SCENE_ID,
    TIME_MS,
    TOTAL_FRAMES,
    VERSION,
    WIDTH,
    run_replay,
)

PNG_RE = re.compile(r"^frame_(\d{4})\.png$")
REQUIRED_RESULT_FIELDS = ["session_id", "score", "time_ms", "version", "scene_id", "result"]
REPLAY_COMPARE_FIELDS = [
    "score",
    "time_ms",
    "version",
    "scene_id",
    "result",
    "total_frames",
    "frame_rate_hz",
    "seed",
    "taps_count",
    "lives_left",
    "targets_spawned",
    "targets_hit",
    "targets_missed",
    "bombs_hit",
    "target_score",
]


class _UnsupportedPNG(ValueError):
    pass


def read_png_size(path: Path) -> tuple[int, int]:
    """只用标准库解析 PNG 签名 + IHDR，返回 (width, height)."""
    with path.open("rb") as fh:
        head = fh.read(24)
    if len(head) < 24 or head[:8] != b"\x89PNG\r\n\x1a\n":
        raise _UnsupportedPNG("bad png signature")
    length, chunk_type = struct.unpack(">I4s", head[8:16])
    if chunk_type != b"IHDR" or length != 13:
        raise _UnsupportedPNG("missing IHDR")
    width, height = struct.unpack(">II", head[16:24])
    return int(width), int(height)


@dataclass
class AlignmentReport:
    session_id: str
    ok: bool
    rate: float
    expected_frames: int
    aligned_frames: int
    png_count: int
    input_log_frames: int
    taps: int
    score: Optional[int] = None
    result: Optional[str] = None
    replay_matched: bool = False
    errors: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["rate_percent"] = round(self.rate * 100, 2)
        return d


def _load_input_log(
    path: Path, expected_frames: int
) -> tuple[List[dict], Dict[int, int], int, List[str]]:
    errors: List[str] = []
    events: List[dict] = []
    move_counts: Dict[int, int] = {}
    taps = 0
    if not path.exists():
        return events, move_counts, taps, [f"missing input log: {path.name}"]
    with path.open("r", encoding="utf-8") as fh:
        for lineno, raw in enumerate(fh, start=1):
            raw = raw.strip()
            if not raw:
                continue
            try:
                ev = json.loads(raw)
            except json.JSONDecodeError as exc:
                errors.append(f"input_log line {lineno}: invalid json ({exc.msg})")
                continue
            if not isinstance(ev, dict):
                errors.append(f"input_log line {lineno}: not an object")
                continue
            for key in ("frame", "event", "x", "y"):
                if key not in ev:
                    errors.append(f"input_log line {lineno}: missing field {key}")
            if any(k not in ev for k in ("frame", "event", "x", "y")):
                continue
            frame, ev_name, x, y = ev["frame"], ev["event"], ev["x"], ev["y"]
            if not isinstance(frame, int) or isinstance(frame, bool):
                errors.append(f"input_log line {lineno}: frame must be int")
                continue
            if ev_name not in ("move", "tap"):
                errors.append(f"input_log line {lineno}: unknown event {ev_name!r}")
                continue
            if not isinstance(x, int) or not isinstance(y, int) or isinstance(x, bool) or isinstance(y, bool):
                errors.append(f"input_log line {lineno}: x,y must be int")
                continue
            if not (0 <= frame < expected_frames):
                errors.append(f"input_log line {lineno}: frame {frame} out of range 0..{expected_frames - 1}")
                continue
            if not (0 <= x < WIDTH and 0 <= y < HEIGHT):
                errors.append(f"input_log line {lineno}: ({x},{y}) out of canvas {WIDTH}x{HEIGHT}")
                continue
            events.append(ev)
            if ev_name == "move":
                move_counts[frame] = move_counts.get(frame, 0) + 1
            else:
                taps += 1
    for frame, count in sorted(move_counts.items()):
        if count != 1:
            errors.append(f"frame {frame}: expected exactly 1 move event, got {count}")
    return events, move_counts, taps, errors


def verify_session(
    session: str,
    root: Optional[Path] = None,
    replay: bool = True,
    check_png_dims: bool = True,
) -> AlignmentReport:
    root = Path(root) if root is not None else ROOT
    session_id = Path(session).name
    session_dir = root / "trajectory" / session_id
    errors: List[str] = []

    if not session_dir.is_dir():
        return AlignmentReport(
            session_id=session_id,
            ok=False,
            rate=0.0,
            expected_frames=TOTAL_FRAMES,
            aligned_frames=0,
            png_count=0,
            input_log_frames=0,
            taps=0,
            errors=[f"session dir not found: trajectory/{session_id}"],
        )

    result_path = session_dir / "run_result.json"
    result: dict = {}
    if not result_path.exists():
        errors.append("missing run_result.json")
    else:
        try:
            result = json.loads(result_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"run_result.json: invalid json ({exc.msg})")
            result = {}
        if not isinstance(result, dict):
            errors.append("run_result.json: not an object")
            result = {}
        for key in REQUIRED_RESULT_FIELDS:
            if key not in result:
                errors.append(f"run_result.json: missing field {key}")

    expected_frames = TOTAL_FRAMES
    if result:
        if result.get("session_id") != session_id:
            errors.append(
                f"run_result.session_id={result.get('session_id')!r} != session dir {session_id!r}"
            )
        if result.get("version") != VERSION:
            errors.append(f"run_result.version={result.get('version')!r} != {VERSION!r}")
        if result.get("scene_id") != SCENE_ID:
            errors.append(f"run_result.scene_id={result.get('scene_id')!r} != {SCENE_ID!r}")
        if result.get("total_frames", TOTAL_FRAMES) != TOTAL_FRAMES:
            errors.append(
                f"run_result.total_frames={result.get('total_frames')!r} != {TOTAL_FRAMES}"
            )
        if result.get("frame_rate_hz", FRAME_RATE_HZ) != FRAME_RATE_HZ:
            errors.append(
                f"run_result.frame_rate_hz={result.get('frame_rate_hz')!r} != {FRAME_RATE_HZ}"
            )
        if result.get("time_ms") != TIME_MS:
            errors.append(f"run_result.time_ms={result.get('time_ms')!r} != {TIME_MS}")
        if result.get("result") not in ("cleared", "timeout", "game_over"):
            errors.append(f"run_result.result={result.get('result')!r} invalid")

    events, move_counts, taps, log_errors = _load_input_log(
        session_dir / "input_log.jsonl", expected_frames
    )
    errors.extend(log_errors)

    # PNG 帧集合
    png_files: Dict[int, Path] = {}
    for p in session_dir.iterdir():
        if p.is_file() and p.name.startswith("frame_") and p.suffix == ".png":
            m = PNG_RE.match(p.name)
            if m is None:
                errors.append(f"bad frame filename: {p.name}")
                continue
            idx = int(m.group(1))
            if idx in png_files:
                errors.append(f"duplicate frame file: {p.name}")
            png_files[idx] = p
    expected_indices = set(range(expected_frames))
    extra_png = sorted(set(png_files) - expected_indices)
    for idx in extra_png:
        errors.append(f"extra frame file: frame_{idx:04d}.png")

    aligned_frames = 0
    missing_frames: List[int] = []
    for idx in range(expected_frames):
        png_ok = False
        path = png_files.get(idx)
        if path is not None:
            try:
                w, h = read_png_size(path)
                png_ok = (w == WIDTH and h == HEIGHT) if check_png_dims else True
                if not png_ok:
                    errors.append(f"frame_{idx:04d}.png size {w}x{h} != {WIDTH}x{HEIGHT}")
            except _UnsupportedPNG as exc:
                errors.append(f"frame_{idx:04d}.png unreadable: {exc}")
                png_ok = False
        has_move = move_counts.get(idx, 0) == 1
        if png_ok and has_move:
            aligned_frames += 1
        elif not has_move:
            missing_frames.append(idx)
    if missing_frames:
        preview = ",".join(str(i) for i in missing_frames[:8])
        suffix = "..." if len(missing_frames) > 8 else ""
        errors.append(f"frames missing move input: {preview}{suffix}")
    missing_png = sorted(expected_indices - set(png_files))
    if missing_png:
        preview = ",".join(str(i) for i in missing_png[:8])
        suffix = "..." if len(missing_png) > 8 else ""
        errors.append(f"missing frame files: {preview}{suffix}")

    rate = aligned_frames / float(expected_frames) if expected_frames else 0.0

    replay_matched = False
    if replay and result and "seed" in result and not log_errors:
        try:
            replayed = run_replay(
                int(result["seed"]), events, session_id=session_id, total_frames=expected_frames
            )
            expected = replayed.to_dict()
            mismatches = []
            for field_name in REPLAY_COMPARE_FIELDS:
                if field_name in result and result.get(field_name) != expected.get(field_name):
                    mismatches.append(
                        f"{field_name}: run_result={result.get(field_name)!r} replay={expected.get(field_name)!r}"
                    )
            if mismatches:
                errors.extend(f"replay mismatch {m}" for m in mismatches)
            else:
                replay_matched = True
        except Exception as exc:  # noqa: BLE001
            errors.append(f"replay failed: {exc}")
    elif replay:
        errors.append("replay skipped: missing seed or invalid input log")

    png_count = len(png_files)
    ok = (
        not errors
        and rate == 1.0
        and png_count == expected_frames
        and len(move_counts) == expected_frames
        and (replay_matched if replay else True)
    )
    return AlignmentReport(
        session_id=session_id,
        ok=ok,
        rate=rate,
        expected_frames=expected_frames,
        aligned_frames=aligned_frames,
        png_count=png_count,
        input_log_frames=len(move_counts),
        taps=taps,
        score=result.get("score") if isinstance(result, dict) else None,
        result=result.get("result") if isinstance(result, dict) else None,
        replay_matched=replay_matched,
        errors=errors,
    )


def format_summary(report: AlignmentReport) -> str:
    pct = round(report.rate * 100, 2)
    prefix = "alignment_ok" if report.ok else "alignment_fail"
    return (
        f"{prefix} {report.session_id} rate={pct:g}% frames={report.expected_frames} "
        f"inputs={report.input_log_frames} taps={report.taps} png={report.png_count} "
        f"score={report.score} result={report.result} replay_matched={report.replay_matched}"
    )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="校验轨迹三要素对齐")
    parser.add_argument("--session", default="session_01")
    parser.add_argument("--root", default=str(ROOT), help="仓库根目录（读取 root/trajectory/<session>）")
    parser.add_argument("--no-replay", action="store_true", help="跳过重放复算")
    args = parser.parse_args(argv)

    report = verify_session(args.session, root=Path(args.root), replay=not args.no_replay)
    print(format_summary(report))
    for err in report.errors:
        print(f"  - {err}")
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
