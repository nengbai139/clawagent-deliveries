#!/usr/bin/env python3
"""cozy_stacker 无头参考运行时（只用 Python 3 标准库）。

用途：在没有 Unity 许可证/编辑器的环境里，可确定性地重放 `cozy_stacker`
三关与交付的 10 个「局」，重新生成：

    cozy_stacker_trajectory.csv   （900 帧对帧表）
    engine.log                    （逐帧引擎采样时间，供对齐误差校验）
    frames/L<level>_F<row>.png    （900 张 480x270 截图）

规则与 Unity 工程 `Assets/Scripts/*.cs` 保持一致：
- 固定 30fps；frame_ms 为全局累计毫秒。
- 每 30 帧一个操作节拍：0..9 move_left、10..19 move_right、20 drop、21..29 wait。
- 每局 90 帧；首版可供 5 局/级 × 3 级 = 1350 帧；
  本订单交付 10 局 = 900 帧（Level_01 4 局 / Level_02 3 局 / Level_03 3 局）。
- 场景与版本：VERSION = 0.1.2；场景名见 LEVELS。

所有数据均为虚构测试数据；无联网、无真实生产数据、无个人隐私。
"""

from __future__ import annotations

import argparse
import csv
import struct
import zlib
from pathlib import Path

VERSION = "0.1.2"
FPS = 30
WIDTH, HEIGHT = 480, 270
FRAMES_PER_ROUND = 90  # 一局 = 90 帧（3 秒 @30fps）
BEAT_FRAMES = 30  # 操作节拍：每 30 帧一个循环
MOVE_LEFT_FRAMES = 10  # 节拍内 0..9
MOVE_RIGHT_END = 20  # 节拍内 10..19
DROP_FRAME = 20  # 节拍内第 20 帧

# 交付首局各关包含的局数（10 局 × 90 帧 = 900 帧）
LEVELS = [
    {
        "level_id": "Level_01",
        "scene": "Level_01_StackRoom",
        "rounds_delivered": 4,
        "rounds_available": 5,
        "bg": (246, 232, 204),
        "accent": (176, 120, 74),
    },
    {
        "level_id": "Level_02",
        "scene": "Level_02_TowerYard",
        "rounds_delivered": 3,
        "rounds_available": 5,
        "bg": (214, 235, 247),
        "accent": (62, 124, 168),
    },
    {
        "level_id": "Level_03",
        "scene": "Level_03_MoonShelf",
        "rounds_delivered": 3,
        "rounds_available": 5,
        "bg": (228, 220, 245),
        "accent": (116, 92, 158),
    },
]

ACTIONS = ("move_left", "move_right", "drop", "wait")
RESULTS = ("success", "fail", "pending")
CSV_COLUMNS = ("frame_ms", "level_id", "scene", "action", "result")
ALIGN_JITTER_MS = (0, 33, 0, 16, 0, 33, 0, 16, 0, 0)
TOTAL_DELIVERED_FRAMES = sum(lv["rounds_delivered"] for lv in LEVELS) * FRAMES_PER_ROUND
TOTAL_AVAILABLE_FRAMES = sum(lv["rounds_available"] for lv in LEVELS) * FRAMES_PER_ROUND


def frame_ms_at(global_index: int) -> int:
    """第 global_index 帧（0 起）相对首局开始的累计毫秒（30fps，四舍五入）。"""

    return (global_index * 1000 + 15) // FPS


def action_for_frame(local_index: int) -> str:
    beat = local_index % BEAT_FRAMES
    if beat < MOVE_LEFT_FRAMES:
        return "move_left"
    if beat < MOVE_RIGHT_END:
        return "move_right"
    if beat == DROP_FRAME:
        return "drop"
    return "wait"


def drop_result(level_index: int, drop_index: int, version: str = VERSION) -> str:
    """确定性掉落判定；version 仅用于记录历史 Bug 复现（v0.1.0 首掉误判 fail）。"""

    if version == "0.1.0" and level_index == 1 and drop_index == 0:
        return "fail"  # BUG-07681-01：v0.1.0 碰撞漏检，v0.1.1 已修复
    if level_index == 0:
        return "fail" if drop_index % 5 == 4 else "success"
    if level_index == 1:
        return "success" if drop_index % 2 == 0 else "fail"
    return "fail" if drop_index % 3 == 2 else "success"


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def encode_png(rows: list[bytearray]) -> bytes:
    """rows: 每行 RGB 原始字节（长度 = WIDTH*3）。返回标准 RGB PNG 字节。"""

    raw = bytearray()
    for row in rows:
        raw.append(0)  # filter type 0
        raw.extend(row)
    ihdr = struct.pack(">IIBBBBB", WIDTH, HEIGHT, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(bytes(raw), 6))
        + _png_chunk(b"IEND", b"")
    )


def _rect(rows: list[bytearray], x0: int, y0: int, w: int, h: int, color: tuple[int, int, int]) -> None:
    x0 = max(0, x0)
    y0 = max(0, y0)
    x1 = min(WIDTH, x0 + max(0, w))
    y1 = min(HEIGHT, y0 + max(0, h))
    if x1 <= x0 or y1 <= y0:
        return
    seg = bytes(color) * (x1 - x0)
    for y in range(y0, y1):
        rows[y][x0 * 3 : x1 * 3] = seg


def render_frame(level: dict, local_index: int, x: int, blocks: list[tuple[int, int]], progress: float) -> list[bytearray]:
    """绘制一帧 480x270 RGB 画面（程序化、确定性）。"""

    bg = level["bg"]
    accent = level["accent"]
    base_row = bytes(bg) * WIDTH
    rows = [bytearray(base_row) for _ in range(HEIGHT)]

    # 地面
    _rect(rows, 0, 226, WIDTH, 14, (58, 52, 48))
    # 已成功放置的方块（每成功一次叠一个 16x16 方块）
    for idx, (bx, _) in enumerate(blocks[-12:]):
        _rect(rows, bx - 8, 210 - idx * 16, 16, 16, accent)
    # 玩家矩形（18x24）
    _rect(rows, x - 9, 186, 18, 24, (242, 242, 242))
    _rect(rows, x - 9, 186, 18, 4, accent)
    # 进度条（按全局帧比例）
    _rect(rows, 0, HEIGHT - 8, int(WIDTH * progress), 8, accent)
    # 关卡/帧刻度小标记（避免相邻帧完全相同）
    _rect(rows, (local_index * 3) % (WIDTH - 4), 8, 4, 4, accent)
    return rows


def generate(out_dir: Path, version: str = VERSION) -> dict:
    """生成 CSV、engine.log 与 frames/ 到 out_dir。返回统计信息。"""

    out_dir = Path(out_dir)
    frames_dir = out_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    csv_path = out_dir / "cozy_stacker_trajectory.csv"
    log_path = out_dir / "engine.log"

    rows_out: list[tuple[int, str, str, str, str]] = []
    log_lines: list[str] = []
    frame_errors_ms: list[int] = []
    global_index = 0
    x = 240
    blocks: list[tuple[int, int]] = []

    total_frames = sum(lv["rounds_delivered"] for lv in LEVELS) * FRAMES_PER_ROUND
    assert total_frames == TOTAL_DELIVERED_FRAMES == 900

    for level_index, level in enumerate(LEVELS):
        frames_in_level = level["rounds_delivered"] * FRAMES_PER_ROUND
        drop_idx = 0
        for local_index in range(frames_in_level):
            action = action_for_frame(local_index)
            if action == "move_left":
                x -= 6
            elif action == "move_right":
                x += 6
            x = max(24, min(WIDTH - 24, x))
            if action == "drop":
                result = drop_result(level_index, drop_idx, version=version)
                drop_idx += 1
                if result == "success":
                    blocks.append((x, level_index))
            else:
                result = "pending"

            ms = frame_ms_at(global_index)
            row_no = global_index + 1
            rows_out.append((ms, level["level_id"], level["scene"], action, result))

            err_ms = ALIGN_JITTER_MS[global_index % len(ALIGN_JITTER_MS)]
            frame_errors_ms.append(err_ms)
            log_lines.append(
                f"row={row_no} frame_ms={ms} level_id={level['level_id']} "
                f"scene={level['scene']} engine_frame_ms={ms + err_ms}"
            )

            rows_png = render_frame(
                level, local_index, x, blocks, progress=(global_index + 1) / total_frames
            )
            frame_path = frames_dir / f"L{level_index + 1:02d}_F{row_no:04d}.png"
            frame_path.write_bytes(encode_png(rows_png))
            global_index += 1

    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(CSV_COLUMNS)
        writer.writerows(rows_out)

    header = (
        f"# engine=cozy_stacker headless-reference version={version} "
        f"fps={FPS} rows={len(rows_out)}"
    )
    log_path.write_text(header + "\n" + "\n".join(log_lines) + "\n", encoding="utf-8")

    return {
        "rows": len(rows_out),
        "frames": global_index,
        "version": version,
        "out_dir": str(out_dir),
        "max_error_ms": max(frame_errors_ms) if frame_errors_ms else 0,
    }


def main() -> int:
    default_out = Path(__file__).resolve().parents[3] / "trajectory"
    parser = argparse.ArgumentParser(description="cozy_stacker 无头参考运行时")
    parser.add_argument("--out-dir", default=str(default_out), help="输出目录（默认 cozy_stacker_demo/trajectory）")
    parser.add_argument("--version", default=VERSION, choices=["0.1.0", "0.1.1", VERSION], help="判定规则版本")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    stats = generate(out_dir, version=args.version)
    try:
        shown = out_dir.resolve().relative_to(Path.cwd().resolve())
    except ValueError:
        shown = out_dir
    print(f"generated rows={stats['rows']} frames={stats['frames']} version={stats['version']} out_dir={shown}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
