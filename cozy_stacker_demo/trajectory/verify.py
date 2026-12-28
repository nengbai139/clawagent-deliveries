#!/usr/bin/env python3
"""cozy_stacker 游玩轨迹对齐校验（只用 Python 3 标准库，不依赖 Unity）。

用法（在 cozy_stacker_demo/ 下）：
    python3 trajectory/verify.py \
        --csv trajectory/cozy_stacker_trajectory.csv \
        --frames trajectory/frames/ \
        --engine-log trajectory/engine.log

校验七项：
1. CSV 表头列名固定为 frame_ms,level_id,scene,action,result
2. CSV 数据行数 = 900
3. frame_ms 非递减且符合 30fps 累计口径（每帧 33/34ms）
4. level_id/scene 合法且匹配；action ∈ 四值；result ∈ 三值
5. 截图目录 900 张 L<level>_F<row>.png，逐行对应 CSV 行号，480x270 PNG
6. engine.log 900 条逐帧记录，字段与 CSV 一致且带 version
7. 引擎采样与 CSV 的 P95 对齐误差 ≤ 1 帧，且 mismatch=0

输出：rows / frames / mismatch / P95_error / RESULT / checks passed。
"""

from __future__ import annotations

import argparse
import csv
import math
import re
import struct
import sys
from pathlib import Path

EXPECTED_COLUMNS = ("frame_ms", "level_id", "scene", "action", "result")
LEVEL_IDS = ("Level_01", "Level_02", "Level_03")
SCENE_BY_LEVEL = {
    "Level_01": "Level_01_StackRoom",
    "Level_02": "Level_02_TowerYard",
    "Level_03": "Level_03_MoonShelf",
}
ALLOWED_ACTIONS = ("move_left", "move_right", "drop", "wait")
ALLOWED_RESULTS = ("success", "fail", "pending")
FPS = 30
EXPECTED_ROWS = 900
MAX_P95_ERROR_FRAMES = 1.0
FRAME_WIDTH, FRAME_HEIGHT = 480, 270
FRAME_NAME_RE = re.compile(r"^L(\d{2})_F(\d{4})\.png$")
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def expected_frame_ms(index: int) -> int:
    """第 index 帧（0 起）的 30fps 累计毫秒，与 headless_game.py 同式。"""

    return (index * 1000 + 15) // FPS


def read_png_size(path: Path) -> tuple[int, int] | None:
    try:
        with path.open("rb") as fh:
            head = fh.read(24)
    except OSError:
        return None
    if len(head) < 24 or head[:8] != PNG_SIGNATURE or head[12:16] != b"IHDR":
        return None
    width, height = struct.unpack(">II", head[16:24])
    return width, height


def parse_engine_log(path: Path) -> tuple[dict[str, str], dict[int, dict[str, str]]]:
    header: dict[str, str] = {}
    entries: dict[int, dict[str, str]] = {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return header, entries
    for line in lines:
        line = line.strip()
        if not line:
            continue
        if line.startswith("#"):
            for part in line.lstrip("# ").split():
                if "=" in part:
                    key, value = part.split("=", 1)
                    header[key] = value
            continue
        fields: dict[str, str] = {}
        for part in line.split():
            if "=" in part:
                key, value = part.split("=", 1)
                fields[key] = value
        try:
            row_no = int(fields.get("row", ""))
        except ValueError:
            continue
        entries[row_no] = fields
    return header, entries


def verify(csv_path: Path, frames_dir: Path, engine_log: Path) -> dict:
    checks: list[tuple[str, bool, str]] = []

    csv_path = Path(csv_path)
    frames_dir = Path(frames_dir)
    engine_log = Path(engine_log)

    # ---- 读取 CSV ----
    rows: list[dict[str, str]] = []
    header_ok = False
    header_error = ""
    try:
        with csv_path.open(newline="", encoding="utf-8") as fh:
            reader = csv.reader(fh)
            raw_header = next(reader, None)
            if raw_header is None:
                header_error = "CSV 为空"
            elif tuple(raw_header) != EXPECTED_COLUMNS:
                header_error = f"表头不符: got={raw_header} expected={list(EXPECTED_COLUMNS)}"
            else:
                header_ok = True
            for raw in reader:
                if not raw:
                    continue
                row = {key: (raw[i] if i < len(raw) else "") for i, key in enumerate(EXPECTED_COLUMNS)}
                rows.append(row)
    except OSError as exc:
        header_error = f"无法读取 CSV: {exc}"
    checks.append(("csv_header", header_ok, header_error))

    # ---- 基础字段解析 ----
    parsed: list[dict] = []
    values_ok = True
    values_error = ""
    cadence_ok = True
    cadence_error = ""
    frame_ms_parse_ok = True
    prev_ms = None
    for idx, row in enumerate(rows):
        try:
            ms = int(row["frame_ms"])
        except (ValueError, KeyError):
            values_ok = False
            frame_ms_parse_ok = False
            values_error = values_error or f"row={idx + 1} frame_ms 非整数"
            ms = None
        if ms is not None:
            if prev_ms is not None and ms < prev_ms:
                cadence_ok = False
                cadence_error = cadence_error or f"row={idx + 1} frame_ms 回退 {prev_ms}->{ms}"
            if ms != expected_frame_ms(idx):
                cadence_ok = False
                cadence_error = cadence_error or f"row={idx + 1} frame_ms={ms} 期望 {expected_frame_ms(idx)}"
            if prev_ms is not None and (ms - prev_ms) not in (33, 34):
                cadence_ok = False
                cadence_error = cadence_error or f"row={idx + 1} 帧间隔 {ms - prev_ms}ms 非 33/34ms"
            prev_ms = ms
        level_id = row.get("level_id", "")
        scene = row.get("scene", "")
        action = row.get("action", "")
        result = row.get("result", "")
        if level_id not in LEVEL_IDS:
            values_ok = False
            values_error = values_error or f"row={idx + 1} level_id 非法: {level_id!r}"
        elif SCENE_BY_LEVEL[level_id] != scene:
            values_ok = False
            values_error = values_error or f"row={idx + 1} scene 与 level_id 不匹配: {scene!r}"
        if action not in ALLOWED_ACTIONS:
            values_ok = False
            values_error = values_error or f"row={idx + 1} action 非法: {action!r}"
        if result not in ALLOWED_RESULTS:
            values_ok = False
            values_error = values_error or f"row={idx + 1} result 非法: {result!r}"
        parsed.append(
            {
                "row": idx + 1,
                "frame_ms": ms,
                "level_id": level_id,
                "scene": scene,
                "action": action,
                "result": result,
            }
        )

    row_count_ok = len(rows) == EXPECTED_ROWS
    checks.append(("row_count", row_count_ok, "" if row_count_ok else f"rows={len(rows)} expected={EXPECTED_ROWS}"))
    checks.append(("frame_ms_cadence", cadence_ok and frame_ms_parse_ok, cadence_error))
    checks.append(("column_values", values_ok, values_error))

    # ---- 截图目录 ----
    mismatch = 0
    frames_error_parts: list[str] = []
    frame_files: dict[str, Path] = {}
    if frames_dir.is_dir():
        for entry in frames_dir.iterdir():
            if entry.is_file():
                frame_files[entry.name] = entry
    else:
        frames_error_parts.append(f"frames 目录不存在: {frames_dir}")

    expected_names: set[str] = set()
    expected_dimensions_ok = True
    for item in parsed:
        level_no = int(item["level_id"].split("_")[-1]) if item["level_id"].split("_")[-1].isdigit() else 0
        name = f"L{level_no:02d}_F{item['row']:04d}.png"
        expected_names.add(name)
        path = frame_files.get(name)
        if path is None:
            mismatch += 1
            frames_error_parts.append(f"缺截图 {name}")
            continue
        size = read_png_size(path)
        if size != (FRAME_WIDTH, FRAME_HEIGHT):
            mismatch += 1
            expected_dimensions_ok = False
            frames_error_parts.append(f"{name} 尺寸异常: {size}")

    extra_names = sorted(set(frame_files) - expected_names)
    if extra_names:
        mismatch += len(extra_names)
        frames_error_parts.append(f"多余文件 {len(extra_names)} 个，如 {extra_names[:3]}")

    bad_frame_names = [name for name in frame_files if not FRAME_NAME_RE.match(name)]
    if bad_frame_names:
        mismatch += len(bad_frame_names)
        frames_error_parts.append(f"命名不符合 L<level>_F<frame>.png: {bad_frame_names[:3]}")

    frames_ok = (
        len(frame_files) == len(parsed)
        and mismatch == 0
        and expected_dimensions_ok
        and frames_dir.is_dir()
    )
    checks.append(("frames_alignment", frames_ok, "; ".join(frames_error_parts[:3])))

    # ---- engine.log 与对齐误差 ----
    log_header, log_entries = parse_engine_log(engine_log)
    log_error_parts: list[str] = []
    log_fields_ok = True
    if "engine" not in log_header:
        log_fields_ok = False
        log_error_parts.append("engine.log 缺少 engine 标识头")
    if "version" not in log_header or not log_header.get("version"):
        log_fields_ok = False
        log_error_parts.append("engine.log 缺少 version")
    if "fps" in log_header:
        try:
            if int(log_header["fps"]) != FPS:
                log_fields_ok = False
                log_error_parts.append(f"engine.log fps={log_header['fps']} != {FPS}")
        except ValueError:
            log_fields_ok = False
            log_error_parts.append("engine.log fps 非整数")
    if len(log_entries) != len(parsed):
        log_fields_ok = False
        log_error_parts.append(f"engine.log 条目数 {len(log_entries)} != {len(parsed)}")

    alignment_errors: list[float] = []
    for item in parsed:
        entry = log_entries.get(item["row"])
        if entry is None:
            mismatch += 1
            log_fields_ok = False
            log_error_parts.append(f"engine.log 缺 row={item['row']}")
            continue
        if (
            entry.get("level_id") != item["level_id"]
            or entry.get("scene") != item["scene"]
            or entry.get("frame_ms") != str(item["frame_ms"])
        ):
            mismatch += 1
            log_fields_ok = False
            log_error_parts.append(f"engine.log row={item['row']} 字段与 CSV 不一致")
        try:
            engine_ms = int(entry.get("engine_frame_ms", ""))
            if item["frame_ms"] is not None:
                error_frames = abs(engine_ms - item["frame_ms"]) * FPS / 1000.0
                alignment_errors.append(error_frames)
        except (ValueError, TypeError):
            mismatch += 1
            log_fields_ok = False
            log_error_parts.append(f"engine.log row={item['row']} engine_frame_ms 非整数")

    extra_log_rows = sorted(set(log_entries) - {item["row"] for item in parsed})
    if extra_log_rows:
        mismatch += len(extra_log_rows)
        log_fields_ok = False
        log_error_parts.append(f"engine.log 多余条目 {extra_log_rows[:3]}")

    checks.append(("engine_log_fields", log_fields_ok, "; ".join(log_error_parts[:3])))

    if alignment_errors:
        sorted_errors = sorted(alignment_errors)
        idx = max(0, math.ceil(0.95 * len(sorted_errors)) - 1)
        p95 = sorted_errors[idx]
    else:
        p95 = float("inf")
    alignment_ok = bool(alignment_errors) and p95 <= MAX_P95_ERROR_FRAMES and mismatch == 0
    checks.append(
        (
            "p95_alignment",
            alignment_ok,
            "" if alignment_ok else f"P95_error={p95:.2f} frames (阈值 {MAX_P95_ERROR_FRAMES}) mismatch={mismatch}",
        )
    )

    # 保证七项检查都在结果里（上面恰好追加 7 项）
    assert len(checks) == 7, f"expected 7 checks, got {len(checks)}"
    passed = sum(1 for _, ok, _ in checks if ok)
    failures = [f"{name}: {msg}" for name, ok, msg in checks if not ok]
    ok = passed == len(checks)

    return {
        "ok": ok,
        "rows": len(rows),
        "frames": len(frame_files),
        "mismatch": mismatch,
        "p95": p95,
        "checks_passed": passed,
        "checks_total": len(checks),
        "failures": failures,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="cozy_stacker 游玩轨迹对齐校验")
    parser.add_argument("--csv", default="trajectory/cozy_stacker_trajectory.csv")
    parser.add_argument("--frames", default="trajectory/frames/")
    parser.add_argument("--engine-log", default="trajectory/engine.log")
    args = parser.parse_args()

    result = verify(Path(args.csv), Path(args.frames), Path(args.engine_log))
    print(f"rows={result['rows']}")
    print(f"frames={result['frames']}")
    print(f"mismatch={result['mismatch']}")
    print(f"P95_error={result['p95']:.2f}")
    print(f"RESULT={'PASS' if result['ok'] else 'FAIL'}")
    if result["ok"]:
        print(f"{result['checks_total']} checks passed")
    else:
        failed = result["checks_total"] - result["checks_passed"]
        print(f"{result['checks_passed']} checks passed, {failed} checks failed")
        for msg in result["failures"]:
            print(f"FAIL: {msg}")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
