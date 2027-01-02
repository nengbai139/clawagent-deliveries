#!/usr/bin/env python3
"""B3MobileTraces 交付物自包含校验器（仅用 Python 标准库）。

用法：
    python3 scripts/check_deliverables.py --root B3MobileTraces/ --min-duration 90 --tolerance-ms 50
    cd B3MobileTraces && python3 scripts/check_deliverables.py --root . --min-duration 90 --tolerance-ms 50

校验内容：
  * 5 个结构/说明文件：README.md、docs/STRUCTURE.md、docs/TRACE_LABEL.md、
    docs/SOURCES.md、docs/LICENSE.md
  * 1 个 Unity 工程（game/）：版本、场景、两个核心脚本、材质与自绘精灵
  * 12 条轨迹三件套：trace_XX.mp4 + inputs_XX.json + result_XX.json
    - mp4 可解析（moov/mvhd/tkhd），竖屏 1080x1920，时长 >= --min-duration
    - inputs 时间戳与帧号按 fps 换算后偏差 <= --tolerance-ms
    - result 的错误率与 P95 按约定公式计算一致
  * 12 条试玩评审：首部三行（版本号/场景名/轨迹）齐全且与轨迹结果一致

参数来源：命令行 --min-duration / --tolerance-ms，缺省读取环境变量
B3_MIN_DURATION_S / B3_TOLERANCE_MS，再缺省为 90 / 50。
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import struct
import sys
from pathlib import Path

DEFAULT_MIN_DURATION_S = 90.0
DEFAULT_TOLERANCE_MS = 50.0

TRACE_COUNT = 12
EXPECTED_WIDTH = 1080
EXPECTED_HEIGHT = 1920
STRUCTURE_FILES = [
    "README.md",
    "docs/STRUCTURE.md",
    "docs/TRACE_LABEL.md",
    "docs/SOURCES.md",
    "docs/LICENSE.md",
]


class CheckError(Exception):
    pass


# --------------------------------------------------------------------------
# MP4 box parsing（纯标准库，不依赖 ffprobe）
# --------------------------------------------------------------------------
def _iter_boxes(data: bytes, start: int, end: int):
    pos = start
    while pos + 8 <= end:
        size = struct.unpack_from(">I", data, pos)[0]
        box_type = data[pos + 4 : pos + 8].decode("latin-1")
        header = 8
        if size == 1:
            if pos + 16 > end:
                break
            size = struct.unpack_from(">Q", data, pos + 8)[0]
            header = 16
        elif size == 0:
            size = end - pos
        if size < header:
            break
        yield box_type, pos + header, pos + size
        pos += size


def parse_mp4_video_info(path: Path) -> dict:
    data = path.read_bytes()
    moov = None
    for box_type, start, end in _iter_boxes(data, 0, len(data)):
        if box_type == "moov":
            moov = (start, end)
            break
    if moov is None:
        raise CheckError(f"{path.name}: 未找到 moov box，不是有效 MP4")
    timescale = None
    duration_units = None
    width = None
    height = None
    for box_type, start, end in _iter_boxes(data, moov[0], moov[1]):
        if box_type == "mvhd":
            version = data[start]
            if version == 1:
                timescale = struct.unpack_from(">I", data, start + 20)[0]
                duration_units = struct.unpack_from(">Q", data, start + 24)[0]
            else:
                timescale = struct.unpack_from(">I", data, start + 12)[0]
                duration_units = struct.unpack_from(">I", data, start + 16)[0]
        elif box_type == "trak" and width is None:
            for t_type, t_start, t_end in _iter_boxes(data, start, end):
                if t_type == "tkhd":
                    version = data[t_start]
                    offset = t_start + (88 if version == 1 else 76)
                    if offset + 8 <= t_end:
                        raw_w, raw_h = struct.unpack_from(">II", data, offset)
                        width = raw_w >> 16
                        height = raw_h >> 16
                    break
    if not timescale or duration_units is None:
        raise CheckError(f"{path.name}: mvhd 缺少 timescale/duration")
    if width is None or height is None:
        raise CheckError(f"{path.name}: tkhd 缺少画面尺寸")
    return {
        "duration_s": duration_units / timescale,
        "width": width,
        "height": height,
        "timescale": timescale,
        "duration_units": duration_units,
    }


# --------------------------------------------------------------------------
# 5 个结构/说明文件
# --------------------------------------------------------------------------
def check_structure_files(root: Path) -> tuple[list[str], int]:
    """返回 (错误列表, 通过的文件数)。"""
    errors: list[str] = []
    passed = 0

    def _check(rel: str, validator) -> None:
        nonlocal passed
        path = root / rel
        if not path.is_file():
            errors.append(f"缺少结构文件 {rel}")
            return
        content = path.read_text(encoding="utf-8")
        if not content.strip():
            errors.append(f"结构文件为空 {rel}")
            return
        file_errors = validator(content)
        if file_errors:
            errors.extend(file_errors)
        else:
            passed += 1

    def _readme(text: str) -> list[str]:
        return [
            f"README.md 缺少可供量/口径声明: {needle}"
            for needle in [
                "12 条轨迹",
                "12 条评审",
                "1 个工程版本",
                "90 秒",
                "1.0.0",
                "移动端",
                "专家",
            ]
            if needle not in text
        ]

    def _structure(text: str) -> list[str]:
        return [
            f"docs/STRUCTURE.md 缺少字段/路径说明: {needle}"
            for needle in [
                "画面",
                "操作",
                "结果",
                "trace_XX.mp4",
                "inputs_XX.json",
                "result_XX.json",
                "1080×1920",
                "timestamp_ms",
                "frame_no",
                "action",
                "result",
                "version",
                "scene",
            ]
            if needle not in text
        ]

    def _sources(text: str) -> list[str]:
        found: list[str] = []
        if "MIT" not in text:
            found.append("docs/SOURCES.md 缺少 MIT 许可证说明")
        for path in sorted(root.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(root).as_posix()
            if f"`{rel}`" not in text:
                found.append(f"docs/SOURCES.md 未列出来源: {rel}")
        return found

    def _license(text: str) -> list[str]:
        return [
            f"docs/LICENSE.md 缺少授权范围: {needle}"
            for needle in ["MIT", "训练", "评测", "改写"]
            if needle not in text
        ]

    def _trace_label(text: str) -> list[str]:
        return [
            f"docs/TRACE_LABEL.md 缺少 trace_{index:02d}"
            for index in range(1, TRACE_COUNT + 1)
            if f"trace_{index:02d}" not in text
        ]

    validators = {
        "README.md": _readme,
        "docs/STRUCTURE.md": _structure,
        "docs/SOURCES.md": _sources,
        "docs/LICENSE.md": _license,
        "docs/TRACE_LABEL.md": _trace_label,
    }
    for rel in STRUCTURE_FILES:
        _check(rel, validators[rel])
    return errors, passed


def _parse_trace_label(root: Path) -> dict[str, dict]:
    path = root / "docs/TRACE_LABEL.md"
    labels: dict[str, dict] = {}
    if not path.is_file():
        return labels
    for line in path.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 4 and re.fullmatch(r"trace_\d{2}", cells[0]):
            labels[cells[0]] = {
                "version": cells[1],
                "scene": cells[2],
                "duration_s": cells[3],
            }
    return labels


# --------------------------------------------------------------------------
# 1 个可运行 Unity 工程
# --------------------------------------------------------------------------
def check_project(root: Path) -> list[str]:
    errors: list[str] = []
    game = root / "game"
    required = [
        "ProjectSettings/ProjectVersion.txt",
        "Packages/manifest.json",
        "Assets/Scripts/GameController.cs",
        "Assets/Scripts/PlayerTrace.cs",
        "Assets/Scenes/SampleScene.unity",
        "README.md",
    ]
    for rel in required:
        if not (game / rel).is_file():
            errors.append(f"game: 缺少 {rel}")
    if errors:
        return errors

    version_text = (game / "ProjectSettings/ProjectVersion.txt").read_text(encoding="utf-8")
    if "2022.3" not in version_text:
        errors.append("game: ProjectVersion.txt 未声明 Unity 2022.3 LTS")

    controller = (game / "Assets/Scripts/GameController.cs").read_text(encoding="utf-8")
    tracer = (game / "Assets/Scripts/PlayerTrace.cs").read_text(encoding="utf-8")
    for needle in ["Application.version", "SceneManager.GetActiveScene().name", "error_rate", "p95"]:
        if needle not in controller:
            errors.append(f"GameController.cs 缺少关键实现: {needle}")
    for needle in [
        "Time.frameCount",
        "requiredDurationSeconds",
        "sampleIntervalFrames",
        "timestamp_ms",
        "frame_no",
        "action",
    ]:
        if needle not in tracer:
            errors.append(f"PlayerTrace.cs 缺少关键实现: {needle}")

    scene_text = (game / "Assets/Scenes/SampleScene.unity").read_text(encoding="utf-8")
    for script in ["GameController.cs", "PlayerTrace.cs"]:
        meta = (game / "Assets/Scripts" / f"{script}.meta").read_text(encoding="utf-8")
        match = re.search(r"guid:\s*([0-9a-f]{32})", meta)
        if not match:
            errors.append(f"game: {script}.meta 缺少 guid")
        elif match.group(1) not in scene_text:
            errors.append(f"game: SampleScene.unity 未挂载 {script}")
    materials = list((game / "Assets/Materials").glob("*.mat"))
    sprites = list((game / "Assets/Sprites").glob("*.png"))
    if not materials:
        errors.append("game: Assets/Materials 下没有材质")
    if not sprites:
        errors.append("game: Assets/Sprites 下没有自绘精灵")
    return errors


# --------------------------------------------------------------------------
# 12 条轨迹三件套
# --------------------------------------------------------------------------
def check_trace(
    root: Path,
    index: int,
    min_duration_s: float,
    tolerance_ms: float,
    labels: dict[str, dict],
) -> list[str]:
    errors: list[str] = []
    tag = f"trace_{index:02d}"
    video_path = root / "traces" / f"trace_{index:02d}.mp4"
    inputs_path = root / "traces" / f"inputs_{index:02d}.json"
    result_path = root / "traces" / f"result_{index:02d}.json"
    for path in (video_path, inputs_path, result_path):
        if not path.is_file():
            errors.append(f"{tag}: 缺少 {path.relative_to(root)}")
    if errors:
        return errors

    try:
        video = parse_mp4_video_info(video_path)
    except CheckError as exc:
        return [f"{tag}: {exc}"]
    if (video["width"], video["height"]) != (EXPECTED_WIDTH, EXPECTED_HEIGHT):
        errors.append(
            f"{tag}: 分辨率 {video['width']}x{video['height']} 不是移动端竖屏 "
            f"{EXPECTED_WIDTH}x{EXPECTED_HEIGHT}"
        )
    if video["duration_s"] + 1e-6 < min_duration_s:
        errors.append(
            f"{tag}: 视频时长 {video['duration_s']:.3f}s < {min_duration_s:.0f}s"
        )

    try:
        inputs = json.loads(inputs_path.read_text(encoding="utf-8"))
        result = json.loads(result_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return errors + [f"{tag}: JSON 解析失败: {exc}"]

    for key in ["version", "scene", "fps", "duration_ms", "events"]:
        if key not in inputs:
            errors.append(f"{tag}: inputs 缺字段 {key}")
    for key in [
        "version",
        "scene",
        "trace_file",
        "total_operations",
        "error_count",
        "error_rate",
        "p95_latency_ms",
        "operations",
    ]:
        if key not in result:
            errors.append(f"{tag}: result 缺字段 {key}")
    if errors:
        return errors

    if inputs.get("trace_id") != tag or result.get("trace_id") != tag:
        errors.append(f"{tag}: trace_id 不一致")
    if result["version"] != inputs["version"]:
        errors.append(f"{tag}: inputs/result 版本号不一致")
    if result["scene"] != inputs["scene"]:
        errors.append(f"{tag}: inputs/result 场景名不一致")
    if result.get("trace_file") != f"{tag}.mp4":
        errors.append(f"{tag}: result.trace_file 未指向 {tag}.mp4")

    fps = inputs["fps"]
    if not isinstance(fps, (int, float)) or fps <= 0:
        errors.append(f"{tag}: fps 非法: {fps!r}")
        return errors
    events = inputs["events"]
    if not events:
        errors.append(f"{tag}: events 为空")
        return errors
    max_events = int(video["duration_s"] * fps) + 1
    max_delta = 0.0
    for event in events:
        for key in ["frame_no", "timestamp_ms", "action", "x", "y"]:
            if key not in event:
                errors.append(f"{tag}: inputs 事件缺字段 {key}")
                return errors
        frame_no = event["frame_no"]
        if not isinstance(frame_no, int) or frame_no < 0 or frame_no >= max_events:
            errors.append(f"{tag}: frame_no={frame_no} 超出视频帧范围 0..{max_events - 1}")
            return errors
        expected_ts = frame_no * 1000.0 / fps
        delta = abs(event["timestamp_ms"] - expected_ts)
        max_delta = max(max_delta, delta)
        if delta > tolerance_ms:
            errors.append(
                f"{tag}: 帧 {frame_no} 时间戳偏差 {delta:.3f}ms > {tolerance_ms}ms"
            )
            return errors
        if event["action"] not in ("tap", "swipe", "hold"):
            errors.append(f"{tag}: 未知 action {event['action']!r}")
        if not (0 <= event["x"] < EXPECTED_WIDTH and 0 <= event["y"] < EXPECTED_HEIGHT):
            errors.append(f"{tag}: 坐标越界 ({event['x']}, {event['y']})")

    video_duration_ms = video["duration_s"] * 1000.0
    if abs(inputs["duration_ms"] - video_duration_ms) > max(1000.0, tolerance_ms):
        errors.append(
            f"{tag}: inputs.duration_ms={inputs['duration_ms']} 与视频时长 "
            f"{video_duration_ms:.1f}ms 不一致"
        )

    operations = result["operations"]
    if len(operations) != len(events):
        errors.append(
            f"{tag}: result 操作数 {len(operations)} != inputs 事件数 {len(events)}"
        )
        return errors
    for event, op in zip(events, operations):
        for key in ["seq", "frame_no", "timestamp_ms"]:
            if op.get(key) != event.get(key):
                errors.append(f"{tag}: inputs/result 第 {event.get('seq')} 条 {key} 不一致")
                return errors
        if not isinstance(op.get("result"), int):
            errors.append(f"{tag}: result 字段不是整数: {op.get('result')!r}")
            return errors

    expected_error_count = sum(1 for op in operations if op["result"] != 0)
    if result["error_count"] != expected_error_count:
        errors.append(
            f"{tag}: error_count={result['error_count']} 与实算 {expected_error_count} 不一致"
        )
    expected_rate = expected_error_count / len(operations)
    if abs(result["error_rate"] - expected_rate) > 1e-6:
        errors.append(
            f"{tag}: error_rate={result['error_rate']} 与实算 {expected_rate:.6f} 不一致"
        )
    durations = sorted(op["duration_ms"] for op in operations)
    expected_p95 = durations[math.ceil(len(durations) * 0.95) - 1]
    if result["p95_latency_ms"] != expected_p95:
        errors.append(
            f"{tag}: p95_latency_ms={result['p95_latency_ms']} 与实算 {expected_p95} 不一致"
        )

    label = labels.get(tag)
    if label is None:
        errors.append(f"{tag}: docs/TRACE_LABEL.md 缺少该轨迹行")
    else:
        if label["version"] != result["version"]:
            errors.append(f"{tag}: TRACE_LABEL 版本号 {label['version']} 不一致")
        if label["scene"] != result["scene"]:
            errors.append(f"{tag}: TRACE_LABEL 场景名 {label['scene']} 不一致")
        try:
            label_duration = float(label["duration_s"])
        except ValueError:
            label_duration = -1.0
        if abs(label_duration - video["duration_s"]) > 0.5:
            errors.append(
                f"{tag}: TRACE_LABEL 时长 {label['duration_s']} 与视频 "
                f"{video['duration_s']:.2f}s 不一致"
            )
    return errors


# --------------------------------------------------------------------------
# 12 条评审
# --------------------------------------------------------------------------
def check_review(root: Path, index: int) -> list[str]:
    errors: list[str] = []
    tag = f"trace_{index:02d}"
    review_path = root / "reviews" / f"review_{index:02d}.md"
    result_path = root / "traces" / f"result_{index:02d}.json"
    if not review_path.is_file():
        return [f"review_{index:02d}: 缺少评审文件"]
    if not result_path.is_file():
        return [f"review_{index:02d}: 缺少 {result_path.relative_to(root)}"]
    text = review_path.read_text(encoding="utf-8")
    result = json.loads(result_path.read_text(encoding="utf-8"))
    header = {}
    header_lines = text.splitlines()[:5]
    for line in header_lines:
        for key in ("版本号", "场景名", "轨迹"):
            if line.startswith(f"{key}:"):
                header[key] = line.split(":", 1)[1].strip()
    for key in ("版本号", "场景名", "轨迹"):
        if key not in header:
            errors.append(f"review_{index:02d}: 首部缺少「{key}:」行")
    if errors:
        return errors
    if header["版本号"] != result["version"]:
        errors.append(
            f"review_{index:02d}: 版本号 {header['版本号']} != {result['version']}"
        )
    if header["场景名"] != result["scene"]:
        errors.append(
            f"review_{index:02d}: 场景名 {header['场景名']} != {result['scene']}"
        )
    if f"{tag}.mp4" not in header["轨迹"]:
        errors.append(f"review_{index:02d}: 轨迹未指向 {tag}.mp4")
    if "评价" not in text:
        errors.append(f"review_{index:02d}: 缺少玩家评价")
    if "问题" not in text and "Bug" not in text:
        errors.append(f"review_{index:02d}: 缺少问题/Bug 记录")
    if "复现" not in text:
        errors.append(f"review_{index:02d}: 缺少 Bug 复现步骤")
    return errors


# --------------------------------------------------------------------------
# 入口
# --------------------------------------------------------------------------
def _env_float(name: str, fallback: float) -> float:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return fallback
    return float(raw)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="B3MobileTraces 交付物校验器")
    parser.add_argument("--root", default=".", help="B3MobileTraces 根目录")
    parser.add_argument(
        "--min-duration",
        type=float,
        default=_env_float("B3_MIN_DURATION_S", DEFAULT_MIN_DURATION_S),
        help="每条轨迹的最短时长（秒），默认 90",
    )
    parser.add_argument(
        "--tolerance-ms",
        type=float,
        default=_env_float("B3_TOLERANCE_MS", DEFAULT_TOLERANCE_MS),
        help="帧号换算时间戳的最大允许偏差（毫秒），默认 50",
    )
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"根目录不存在: {args.root}", file=sys.stderr)
        return 2

    errors: list[str] = []
    structure_errors, structure_passed = check_structure_files(root)
    errors.extend(structure_errors)

    project_errors = check_project(root)
    errors.extend(project_errors)
    project_passed = 1 if not project_errors else 0

    labels = _parse_trace_label(root)
    traces_passed = 0
    for index in range(1, TRACE_COUNT + 1):
        trace_errors = check_trace(
            root, index, args.min_duration, args.tolerance_ms, labels
        )
        if trace_errors:
            errors.extend(trace_errors)
        else:
            traces_passed += 1

    reviews_passed = 0
    for index in range(1, TRACE_COUNT + 1):
        review_errors = check_review(root, index)
        if review_errors:
            errors.extend(review_errors)
        else:
            reviews_passed += 1

    summary = (
        f"{traces_passed} traces passed, {reviews_passed} reviews passed, "
        f"{project_passed} project passed, {structure_passed} structure files passed"
    )
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        print(f"FAILED: {summary}", file=sys.stderr)
        return 1
    print(summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
