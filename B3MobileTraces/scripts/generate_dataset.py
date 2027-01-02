#!/usr/bin/env python3
"""确定性生成 B3MobileTraces 的轨迹三件套与试玩评审。

所有数据均为虚构，由固定随机种子（SEED=16719）生成，不读取任何真实数据。

用法（在仓库根目录执行）：
    python3 B3MobileTraces/scripts/generate_dataset.py --out-dir /tmp/regen
    python3 B3MobileTraces/scripts/generate_dataset.py --out-dir B3MobileTraces --with-video

--with-video 需要 ffmpeg（或在环境变量 FFMPEG_BIN 中指定可执行文件路径）。
不传 --with-video 时只生成 inputs_*.json / result_*.json / reviews/review_*.md，
用于验证交付数据可重新生成且逐字节一致。
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import shutil
import subprocess
import sys
from pathlib import Path

SEED = 16719
TRACE_COUNT = 12
VERSION = "1.0.0"
FPS = 30
DURATION_SECONDS = 90
DURATION_MS = DURATION_SECONDS * 1000
WIDTH = 1080
HEIGHT = 1920
SAMPLE_INTERVAL_FRAMES = 10
TOTAL_FRAMES = FPS * DURATION_SECONDS  # 2700

RESULT_OK = 0
RESULT_INVALID_TAP = 101
RESULT_OUT_OF_BOUNDS = 102
RESULT_TIMEOUT = 103

SCENES = [
    "矿车回廊",
    "熔岩吊桥",
    "冰面回旋",
    "齿轮高塔",
    "暗涌水道",
    "风暴栈道",
    "镜像迷宫",
    "沙丘滑降",
    "磁暴广场",
    "藤蔓深井",
    "钟摆大厅",
    "星轨平台",
]

SCENE_EN = [
    "MinecartCorridor",
    "LavaSuspensionBridge",
    "IceSpiral",
    "GearTower",
    "UndercurrentChannel",
    "StormWalkway",
    "MirrorMaze",
    "DuneDescent",
    "MagnetPlaza",
    "VineShaft",
    "PendulumHall",
    "StarlitPlatform",
]

PLAYER_REVIEW_TEMPLATES = [
    "专家级节奏紧凑，前 30 秒容错低但判定稳定；连续冲刺段操作反馈与画面一致。",
    "关卡辨识度高，移动端竖屏触控区域宽敞；中段陷阱提示略弱，需要二次尝试。",
    "难度曲线合理，失败后重开等待时间短；高分路线依赖精确滑动手势。",
    "画面层次清晰，帧率稳定；第 40 秒后的连续跳跃对拇指跨度要求偏高。",
    "专家模式下的计时压力明显，操作反馈及时；建议加强边界落点的视觉提示。",
    "整体手感流畅，连续操作时坐标判定准确；少数快速连点被识别为误触。",
    "场景机关逻辑自洽，失败原因可追溯；第 60 秒处存在一次明显的输入延迟。",
    "移动端单手操作可行，滑动响应与轨迹一致；高难度段建议增加存档点。",
    "关卡美术统一，危险区域颜色对比明确；高速滑行段转向判定略严。",
    "专家难度下重试动力足，失败提示清楚；长按类操作缺少进度可视化。",
    "节奏变化丰富，触控采样与轨迹对齐；Boss 段连续操作对帧率敏感。",
    "整体完成度高，轨迹记录完整可复现；建议修正一次边界越界误判。",
]

ISSUE_TEMPLATES = [
    "高速滑动时，画面角色与输入坐标存在 1 帧级视觉滞后（未超过 50ms 对齐容差）。",
    "贴近屏幕右侧边缘（x > 1040）的点击偶发被判定为越界（result=102）。",
    "连续两次快速点击间隔小于 80ms 时，第二次点击偶发超时（result=103）。",
    "长按操作结束后的滑动手势，起点坐标沿用了上一次触点位置。",
    "专家难度下第 45 秒左右的移动平台边缘，角色站立判定偏窄。",
    "触控采样帧间隔固定为 10 帧，极快手势的中间轨迹未被采样。",
    "滑动操作 end_x/end_y 在屏幕底部边缘会被钳制到 y=1919。",
    "失败后立即重试时，上一局结果状态在新一局首帧短暂残留。",
    "连续三次点击同一位置时，第三次点击的反馈音效缺失。",
    "长按过程中轻微移动手指会被识别为滑动，导致提前松开。",
    "钟摆命中判定与视觉边缘存在约 6px 偏差。",
    "星轨平台最后 10 秒的移动速度略高于设计值，容错空间偏小。",
]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="生成 B3MobileTraces 虚构数据集")
    parser.add_argument(
        "--out-dir",
        default=str(Path(__file__).resolve().parents[1]),
        help="输出根目录（默认：B3MobileTraces/）",
    )
    parser.add_argument(
        "--with-video",
        action="store_true",
        help="同时调用 ffmpeg 生成 trace_XX.mp4（1080x1920 竖屏、30fps、90 秒）",
    )
    parser.add_argument(
        "--ffmpeg-bin",
        default=os.environ.get("FFMPEG_BIN") or shutil.which("ffmpeg") or "",
        help="ffmpeg 可执行文件路径（默认从 PATH 或 FFMPEG_BIN 读取）",
    )
    return parser.parse_args(argv)


def _frame_timestamp_ms(frame_no: int) -> int:
    return int(round(frame_no * 1000.0 / FPS))


def _build_trace(index: int, rng: random.Random) -> tuple[dict, dict]:
    scene = SCENES[index - 1]
    error_probability = 0.06 + 0.01 * (index % 6)  # 6% ~ 11%，专家级失误率
    events: list[dict] = []
    ops: list[dict] = []
    action_cycle = ["tap", "swipe", "hold"]
    seq = 0
    for frame_no in range(SAMPLE_INTERVAL_FRAMES, TOTAL_FRAMES, SAMPLE_INTERVAL_FRAMES):
        seq += 1
        action = action_cycle[(seq + index) % len(action_cycle)]
        x = rng.randint(80, WIDTH - 80)
        y = rng.randint(160, HEIGHT - 160)
        event = {
            "seq": seq,
            "frame_no": frame_no,
            "timestamp_ms": _frame_timestamp_ms(frame_no),
            "action": action,
            "x": x,
            "y": y,
        }
        duration_ms = rng.randint(80, 420)
        roll = rng.random()
        if roll < error_probability:
            result = rng.choice([RESULT_INVALID_TAP, RESULT_OUT_OF_BOUNDS, RESULT_TIMEOUT])
        else:
            result = RESULT_OK
        if action == "swipe":
            end_x = min(max(x + rng.randint(-420, 420), 0), WIDTH - 1)
            end_y = min(max(y + rng.randint(-640, 640), 0), HEIGHT - 1)
            event["end_x"] = end_x
            event["end_y"] = end_y
            duration_ms = rng.randint(140, 520)
        elif action == "hold":
            duration_ms = rng.randint(600, 1800)
        events.append(event)
        ops.append(
            {
                "seq": seq,
                "frame_no": frame_no,
                "timestamp_ms": event["timestamp_ms"],
                "action": action,
                "result": result,
                "duration_ms": duration_ms,
            }
        )

    inputs = {
        "trace_id": f"trace_{index:02d}",
        "version": VERSION,
        "scene": scene,
        "scene_en": SCENE_EN[index - 1],
        "difficulty": "expert",
        "platform": "mobile",
        "orientation": "portrait",
        "resolution": {"width": WIDTH, "height": HEIGHT},
        "fps": FPS,
        "duration_ms": DURATION_MS,
        "sample_interval_frames": SAMPLE_INTERVAL_FRAMES,
        "required_duration_ms": DURATION_MS,
        "completed": True,
        "events": events,
    }

    durations = sorted(op["duration_ms"] for op in ops)
    p95_index = max(0, math.ceil(len(durations) * 0.95) - 1)
    error_count = sum(1 for op in ops if op["result"] != RESULT_OK)
    total_operations = len(ops)
    result_doc = {
        "trace_id": f"trace_{index:02d}",
        "version": VERSION,
        "scene": scene,
        "scene_en": SCENE_EN[index - 1],
        "trace_file": f"trace_{index:02d}.mp4",
        "inputs_file": f"inputs_{index:02d}.json",
        "fps": FPS,
        "duration_ms": DURATION_MS,
        "result_initial": RESULT_OK,
        "total_operations": total_operations,
        "error_count": error_count,
        "error_rate": round(error_count / total_operations, 6),
        "p95_latency_ms": durations[p95_index],
        "result_codes": {
            "0": "成功",
            "101": "无效点击",
            "102": "越界操作",
            "103": "操作超时",
        },
        "operations": ops,
    }
    return inputs, result_doc


def _build_review(index: int, inputs: dict, result_doc: dict) -> str:
    trace_id = f"trace_{index:02d}"
    ops = result_doc["operations"]
    error_ops = [op for op in ops if op["result"] != RESULT_OK]
    if error_ops:
        sample = error_ops[0]
        repro = (
            f"1. 启动版本 {VERSION}，进入场景「{inputs['scene']}」（{inputs['scene_en']}）。\n"
            f"2. 回放 `{trace_id}.mp4`，定位到帧号 {sample['frame_no']}"
            f"（时间戳 {sample['timestamp_ms']}ms，操作 `{sample['action']}`）。\n"
            f"3. 按 `inputs_{index:02d}.json` 中同帧号的坐标执行操作，"
            f"`result_{index:02d}.json` 记录 result={sample['result']}。"
        )
    else:
        repro = (
            f"1. 启动版本 {VERSION}，进入场景「{inputs['scene']}」（{inputs['scene_en']}）。\n"
            f"2. 按 `inputs_{index:02d}.json` 完整回放 `{trace_id}.mp4` 90 秒。\n"
            f"3. 全部操作 result=0，未复现失败。"
        )
    return (
        f"版本号: {VERSION}\n"
        f"场景名: {inputs['scene']}\n"
        f"轨迹: {trace_id}.mp4\n"
        f"\n"
        f"# 试玩评审 review_{index:02d}\n"
        f"\n"
        f"- 轨迹三件套: `traces/{trace_id}.mp4` / `traces/inputs_{index:02d}.json` / "
        f"`traces/result_{index:02d}.json`\n"
        f"- 场景代号: `{inputs['scene_en']}`\n"
        f"- 难度: 专家（{inputs['difficulty']}）\n"
        f"- 操作总数: {result_doc['total_operations']}，"
        f"错误数: {result_doc['error_count']}，"
        f"错误率: {result_doc['error_rate']:.4f}，"
        f"P95 操作耗时: {result_doc['p95_latency_ms']}ms\n"
        f"\n"
        f"## 玩家评价\n"
        f"{PLAYER_REVIEW_TEMPLATES[index - 1]}\n"
        f"\n"
        f"## 发现的问题\n"
        f"{ISSUE_TEMPLATES[index - 1]}\n"
        f"\n"
        f"## Bug 复现\n"
        f"{repro}\n"
        f"\n"
        f"## 关联信息\n"
        f"- 版本: {VERSION}\n"
        f"- 场景: {inputs['scene']}\n"
        f"- 轨迹文件: traces/{trace_id}.mp4\n"
        f"- 输入文件: traces/inputs_{index:02d}.json\n"
        f"- 结果文件: traces/result_{index:02d}.json\n"
    )


def _video_filter(index: int) -> str:
    colors = ["0x2ec4b6", "0xe71d36", "0xff9f1c", "0x8e7dbe", "0x3a86ff", "0x06d6a0"]
    fg = colors[(index - 1) % len(colors)]
    bg = "0x0b1220" if index % 2 else "0x111827"
    offset = (index * 97) % 600
    return (
        f"color=c={bg}:s={WIDTH}x{HEIGHT}:r={FPS}:d={DURATION_SECONDS},"
        f"drawbox=x='mod(t*140+{offset},960)':y='mod(t*220+{offset},1780)':"
        f"w=120:h=120:color={fg}@1.0:t=fill,"
        f"drawbox=x='mod(t*90+{offset * 2},900)':y='mod(t*130+{offset},1500)':"
        f"w=180:h=180:color=0xffffff@0.35:t=fill,"
        f"drawbox=x=60:y=60:w=960:h=10:color={fg}@0.8:t=fill"
    )


def _render_video(ffmpeg_bin: str, destination: Path, index: int) -> None:
    cmd = [
        ffmpeg_bin,
        "-y",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        _video_filter(index),
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-crf",
        "36",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        "-t",
        str(DURATION_SECONDS),
        str(destination),
    ]
    subprocess.run(cmd, check=True)


def generate(out_dir: Path, *, with_video: bool, ffmpeg_bin: str) -> None:
    traces_dir = out_dir / "traces"
    reviews_dir = out_dir / "reviews"
    traces_dir.mkdir(parents=True, exist_ok=True)
    reviews_dir.mkdir(parents=True, exist_ok=True)
    if with_video and not ffmpeg_bin:
        raise SystemExit("--with-video 需要 ffmpeg：请安装 ffmpeg 或设置 FFMPEG_BIN")

    rng = random.Random(SEED)
    for index in range(1, TRACE_COUNT + 1):
        inputs, result_doc = _build_trace(index, rng)
        (traces_dir / f"inputs_{index:02d}.json").write_text(
            json.dumps(inputs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        (traces_dir / f"result_{index:02d}.json").write_text(
            json.dumps(result_doc, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        (reviews_dir / f"review_{index:02d}.md").write_text(
            _build_review(index, inputs, result_doc), encoding="utf-8"
        )
        if with_video:
            _render_video(
                ffmpeg_bin, traces_dir / f"trace_{index:02d}.mp4", index
            )


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    generate(Path(args.out_dir), with_video=args.with_video, ffmpeg_bin=args.ffmpeg_bin)
    print(f"generated {TRACE_COUNT} traces/reviews into {args.out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
