#!/usr/bin/env python3
"""交付物自检脚本：7 项检查，逐项打印结果，全部通过输出 `7 passed`。

仅依赖 Python 3 标准库；不依赖 Node.js / 浏览器 / 网络 / 数据库。
用法（仓库根目录）：
    python3 scripts/verify_deliverables.py --root casual-puzzle-trajectory
用法（包目录内）：
    python3 ../scripts/verify_deliverables.py --root .
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

REQUIRED_FILES = [
    "README.md",
    "DESIGN.md",
    "CHANGELOG.md",
    "LICENSE.md",
    "game/index.html",
    "game/styles.css",
    "game/game.js",
    "game/levels.js",
    "trajectory/session-01-easy.jsonl",
    "trajectory/session-02-hard.jsonl",
    "trajectory/schema.md",
    "review/review-session-01.md",
    "review/review-session-02.md",
    "review/bug-repro.md",
    "review/repro.mjs",
    "tools/generate_assets.py",
    "tools/record_trajectories.mjs",
]

EXPECTED_SESSIONS = {
    "session-01-easy.jsonl": {"scene_id": "S-H01", "level_id": "hard-01", "review": "review-session-01.md"},
    "session-02-hard.jsonl": {"scene_id": "S-H03", "level_id": "hard-03", "review": "review-session-02.md"},
}

EXPECTED_FRAME_KEYS = ["frame_id", "timestamp_ms", "operation", "result_state", "scene_id"]
REQUIRED_RESULT_KEYS = [
    "accepted",
    "reason",
    "level_id",
    "moves_left",
    "score",
    "score_delta",
    "target_score",
    "combo",
    "max_combo",
    "cleared",
    "matched_cells",
    "cascade_steps",
    "reshuffled",
    "status",
    "board",
    "screen_hash",
]

SEVERITIES = {"blocker", "major", "minor", "suggestion"}


class CheckError(AssertionError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise CheckError(message)


# ---------------------------------------------------------------- 公共解析
def parse_levels(root: Path) -> dict:
    src = (root / "game" / "levels.js").read_text(encoding="utf-8")
    version_match = re.search(r"var VERSION = '([^']+)'", src)
    require(version_match is not None, "levels.js 缺少 VERSION")
    ids = re.findall(r"\bid:\s*'([^']+)'", src)
    scenes = re.findall(r"\bscene_id:\s*'([^']+)'", src)
    names = re.findall(r"\bname:\s*'([^']+)'", src)
    diffs = re.findall(r"\bdifficulty:\s*'([^']+)'", src)
    limits = [int(x) for x in re.findall(r"\bmove_limit:\s*(\d+)", src)]
    targets = [int(x) for x in re.findall(r"\btarget_score:\s*(\d+)", src)]
    obstacles = [json.loads(x) for x in re.findall(r"\bobstacles:\s*(\[[^\n]*\])", src)]
    seeds = [int(x) for x in re.findall(r"\bseed:\s*(\d+)", src)]
    lengths = {len(ids), len(scenes), len(names), len(diffs), len(limits), len(targets), len(obstacles), len(seeds)}
    require(lengths == {3}, f"levels.js 应解析出 3 个关卡，实际 lengths={lengths}")
    levels = []
    for i in range(3):
        levels.append(
            {
                "id": ids[i],
                "scene_id": scenes[i],
                "name": names[i],
                "difficulty": diffs[i],
                "move_limit": limits[i],
                "target_score": targets[i],
                "obstacles": [tuple(pair) for pair in obstacles[i]],
                "seed": seeds[i],
            }
        )
    return {"version": version_match.group(1), "levels": levels}


def read_jsonl(path: Path) -> list[dict]:
    lines = [line for line in path.read_text(encoding="utf-8").split("\n") if line.strip()]
    require(len(lines) > 0, f"{path} 为空")
    return [json.loads(line) for line in lines]


def screen_hash(board: list[list[int]], score: int, moves_left: int, status: str) -> str:
    text = (
        ";".join(",".join(str(v) for v in row) for row in board)
        + "|"
        + str(score)
        + "|"
        + str(moves_left)
        + "|"
        + status
    )
    h = 0x811C9DC5
    for ch in text:
        h = ((h ^ ord(ch)) * 0x01000193) & 0xFFFFFFFF
    return f"{h:08x}"


def find_matches(board: list[list[int]]) -> list[list[int]]:
    rows, cols = len(board), len(board[0])
    seen: set[tuple[int, int]] = set()
    out: list[list[int]] = []

    def add(r: int, c: int) -> None:
        if (r, c) not in seen:
            seen.add((r, c))
            out.append([r, c])

    for r in range(rows):
        c = 0
        while c < cols:
            value = board[r][c]
            if value < 0:
                c += 1
                continue
            end = c + 1
            while end < cols and board[r][end] == value:
                end += 1
            if end - c >= 3:
                for k in range(c, end):
                    add(r, k)
            c = end
    for c in range(cols):
        r = 0
        while r < rows:
            value = board[r][c]
            if value < 0:
                r += 1
                continue
            bottom = r + 1
            while bottom < rows and board[bottom][c] == value:
                bottom += 1
            if bottom - r >= 3:
                for k in range(r, bottom):
                    add(k, c)
            r = bottom
    out.sort(key=lambda p: (p[0], p[1]))
    return out


def p95_nearest_rank(intervals: list[int]) -> int:
    sorted_values = sorted(intervals)
    rank = max(1, math.ceil(0.95 * len(sorted_values)))
    return sorted_values[rank - 1]


# ---------------------------------------------------------------- 7 项检查
def check_01_structure(root: Path) -> str:
    missing = [rel for rel in REQUIRED_FILES if not (root / rel).is_file()]
    empty = [rel for rel in REQUIRED_FILES if (root / rel).is_file() and (root / rel).stat().st_size == 0]
    require(not missing, f"缺少文件: {missing}")
    require(not empty, f"空文件: {empty}")
    actual_jsonl = sorted(p.name for p in (root / "trajectory").glob("*.jsonl"))
    require(
        actual_jsonl == sorted(EXPECTED_SESSIONS),
        f"trajectory/*.jsonl 应为 {sorted(EXPECTED_SESSIONS)}，实际 {actual_jsonl}",
    )
    assets = sorted(p.relative_to(root).as_posix() for p in (root / "game" / "assets").iterdir() if p.is_file())
    require(len(assets) == 12, f"game/assets/ 应有 12 个文件，实际 {len(assets)}")
    docs = ["DESIGN.md", "CHANGELOG.md", "LICENSE.md", "README.md"]
    require(all((root / d).is_file() for d in docs), "根说明文件不全")
    return f"required={len(REQUIRED_FILES)} missing=0 empty=0 sessions={len(actual_jsonl)} assets={len(assets)}"


def check_02_game_static(root: Path) -> str:
    levels_info = parse_levels(root)
    levels = levels_info["levels"]
    require([l["move_limit"] for l in levels] == [18, 15, 12], "关卡步数上限应为 18/15/12")
    targets = [l["target_score"] for l in levels]
    require(targets == sorted(targets) and len(set(targets)) == 3, f"目标分应严格递增，实际 {targets}")
    require(all(l["difficulty"] == "hard" for l in levels), "3 个关卡都应为 difficulty=hard")
    require(len({l["scene_id"] for l in levels}) == 3, "scene_id 应唯一")
    require(all(len(l["obstacles"]) >= 1 for l in levels), "每个关卡都应有初始障碍格")
    require(all(0 <= r < 8 and 0 <= c < 8 for l in levels for r, c in l["obstacles"]), "障碍格坐标越界")

    html = (root / "game" / "index.html").read_text(encoding="utf-8")
    css = (root / "game" / "styles.css").read_text(encoding="utf-8")
    js = (root / "game" / "game.js").read_text(encoding="utf-8")

    refs = re.findall(r'(?:src|href)=["\']([^"\']+)["\']', html)
    require("styles.css" in refs and "levels.js" in refs and "game.js" in refs, f"index.html 本地引用不全: {refs}")
    for ref in refs:
        require(not re.match(r"^(?:https?:)?//", ref), f"index.html 不允许外部依赖: {ref}")
        require((root / "game" / ref).is_file(), f"index.html 引用的文件不存在: {ref}")
    require("http://" not in css and "https://" not in css, "styles.css 不应含外部 URL")
    require('id="board-canvas"' in html, "index.html 缺少 board-canvas")
    require(re.search(r'<canvas[^>]*width="480"[^>]*height="480"', html) is not None, "画布尺寸应为 480x480")

    js_ids = set(re.findall(r"getElementById\('([^']+)'\)", js))
    html_ids = set(re.findall(r'id="([^"]+)"', html))
    missing_ids = sorted(js_ids - html_ids)
    require(not missing_ids, f"game.js 引用了 index.html 不存在的 id: {missing_ids}")

    functions = ["recordFrame", "trySwap", "resolveCascades", "findMatches", "findValidMoves", "screenHash"]
    for fn in functions:
        require(fn in js, f"game.js 缺少 {fn}")
    require("COMBO_STEP = 0.5" in js, "game.js 连击步长应为 0.5（倍率 1+0.5*(n-1)）")
    require("OBSTACLE" in js and "movesLeft -= 1" in js, "game.js 应实现障碍与步数扣减")
    # 关卡参数（步数/目标分/障碍/种子）只允许存在于 levels.js，不允许硬编码进引擎
    for literal in ["6014", "6079", "7122", "900", "1100", "1350"]:
        require(literal not in js, f"关卡参数被硬编码在 game.js: {literal}")
    for ref in ["this.level.move_limit", "this.level.target_score", "this.level.seed"]:
        require(ref in js, f"game.js 应通过关卡配置读取 {ref}")
    require("level.obstacles" in js, "game.js 应通过关卡配置读取 level.obstacles")

    tile_block = re.search(r"var TILE_ASSETS = \[(.*?)\];", js, re.S)
    require(tile_block is not None, "game.js 缺少 TILE_ASSETS")
    tiles = re.findall(r"'([^']+)'", tile_block.group(1))
    require(len(tiles) == 6, f"TILE_ASSETS 应有 6 项，实际 {len(tiles)}")
    extra_assets = []
    for const_name in ["OBSTACLE_ASSET", "BACKDROP_ASSET"]:
        m = re.search(rf"var {const_name} = '([^']+)'", js)
        require(m is not None, f"game.js 缺少 {const_name}")
        extra_assets.append(m.group(1))
    for asset in tiles + extra_assets:
        require((root / "game" / asset).is_file(), f"game.js 引用的素材不存在: {asset}")
    require("http://" not in js and "https://" not in js, "game.js 不应含外部 URL")
    return (
        f"levels=3 hard=3 moves=18/15/12 targets={targets} "
        f"local_refs={len(refs)} js_ids={len(js_ids)} tile_assets=6"
    )


def _validate_trajectory(root: Path, name: str, levels_by_id: dict, levels_by_scene: dict) -> list[dict]:
    path = root / "trajectory" / name
    frames = read_jsonl(path)
    expected = EXPECTED_SESSIONS[name]
    level = levels_by_id[expected["level_id"]]
    require(level["scene_id"] == expected["scene_id"], f"{name} 关卡表 scene_id 不一致")
    prev_board = None
    prev_score = 0
    prev_moves = level["move_limit"]
    prev_max_combo = 0
    prev_ts = -1
    terminal_seen = False

    for index, frame in enumerate(frames):
        expected_frame_id = f"F{index + 1:04d}"
        require(isinstance(frame, dict), f"{name} 第 {index + 1} 行不是对象")
        require(list(frame.keys()) == EXPECTED_FRAME_KEYS, f"{name} {expected_frame_id} 顶层字段/顺序错误: {list(frame.keys())}")
        require(frame["frame_id"] == expected_frame_id, f"{name} frame_id 应为 {expected_frame_id}")
        ts = frame["timestamp_ms"]
        require(isinstance(ts, int) and not isinstance(ts, bool) and ts >= 0, f"{name} {expected_frame_id} timestamp_ms 非法")
        require(ts > prev_ts, f"{name} {expected_frame_id} timestamp_ms 非严格递增: {prev_ts} -> {ts}")
        prev_ts = ts
        require(frame["scene_id"] == expected["scene_id"], f"{name} {expected_frame_id} scene_id 错误")
        require(not terminal_seen, f"{name} 终局后仍存在后续帧 {expected_frame_id}")

        op = frame["operation"]
        require(isinstance(op, dict) and list(op.keys()) == ["type", "from", "to"], f"{name} {expected_frame_id} operation 字段错误")
        require(op["type"] == "swap", f"{name} {expected_frame_id} operation.type 应为 swap")
        from_cell, to_cell = op["from"], op["to"]
        require(
            isinstance(from_cell, list)
            and isinstance(to_cell, list)
            and len(from_cell) == 2
            and len(to_cell) == 2
            and all(isinstance(v, int) and not isinstance(v, bool) and 0 <= v < 8 for v in from_cell + to_cell),
            f"{name} {expected_frame_id} operation 坐标非法",
        )

        rs = frame["result_state"]
        require(isinstance(rs, dict), f"{name} {expected_frame_id} result_state 不是对象")
        missing = [key for key in REQUIRED_RESULT_KEYS if key not in rs]
        require(not missing, f"{name} {expected_frame_id} result_state 缺字段: {missing}")
        require(rs["level_id"] == expected["level_id"], f"{name} {expected_frame_id} level_id 错误")
        require(rs["target_score"] == level["target_score"], f"{name} {expected_frame_id} target_score 错误")
        require(rs["status"] in {"playing", "won", "lost"}, f"{name} {expected_frame_id} status 非法")
        require(isinstance(rs["accepted"], bool), f"{name} {expected_frame_id} accepted 应为 bool")
        require(rs["combo"] >= 0 and rs["max_combo"] >= 0, f"{name} {expected_frame_id} combo 非法")
        require(rs["max_combo"] >= prev_max_combo, f"{name} {expected_frame_id} max_combo 回退")
        require(rs["max_combo"] >= rs["combo"], f"{name} {expected_frame_id} max_combo < combo")

        board = rs["board"]
        require(
            isinstance(board, list)
            and len(board) == 8
            and all(isinstance(row, list) and len(row) == 8 for row in board),
            f"{name} {expected_frame_id} board 应为 8x8",
        )
        require(
            all(isinstance(v, int) and not isinstance(v, bool) and -1 <= v <= 5 for row in board for v in row),
            f"{name} {expected_frame_id} board 取值越界",
        )
        obstacle_cells = {(r, c) for r in range(8) for c in range(8) if board[r][c] == -1}
        require(obstacle_cells == set(level["obstacles"]), f"{name} {expected_frame_id} 障碍格与关卡定义不一致")
        require(rs["screen_hash"] == screen_hash(board, rs["score"], rs["moves_left"], rs["status"]), f"{name} {expected_frame_id} screen_hash 不一致")
        require(rs["moves_left"] >= 0, f"{name} {expected_frame_id} moves_left 非法")

        matched_cells = rs["matched_cells"]
        cascade_steps = rs["cascade_steps"]
        require(isinstance(matched_cells, list) and isinstance(cascade_steps, list), f"{name} {expected_frame_id} 消除明细类型错误")
        require(rs["cleared"] == len(matched_cells), f"{name} {expected_frame_id} cleared 与 matched_cells 数量不符")
        require(sum(step["cleared"] for step in cascade_steps) == rs["cleared"], f"{name} {expected_frame_id} cascade_steps 合计不符")
        require(len(cascade_steps) == rs["combo"], f"{name} {expected_frame_id} combo 与 cascade_steps 层数不符")
        for step_index, step in enumerate(cascade_steps, start=1):
            multiplier = 1 + 0.5 * (step_index - 1)
            require(step["combo"] == step_index, f"{name} {expected_frame_id} cascade combo 序号错误")
            require(abs(step["multiplier"] - multiplier) < 1e-9, f"{name} {expected_frame_id} 连击倍率错误")
            require(step["points"] == round(step["cleared"] * 10 * multiplier), f"{name} {expected_frame_id} 连击分数错误")

        if not rs["accepted"]:
            require(rs["reason"] in {"out_of_bounds", "obstacle", "not_adjacent", "no_match", "game_over"}, f"{name} {expected_frame_id} reason 非法")
            require(rs["score_delta"] == 0 and rs["cleared"] == 0 and rs["combo"] == 0, f"{name} {expected_frame_id} 无效操作得分/消除应为 0")
            require(rs["score"] == prev_score, f"{name} {expected_frame_id} 无效操作不得改分")
            require(rs["moves_left"] == prev_moves, f"{name} {expected_frame_id} 无效操作不得扣步")
            if prev_board is not None:
                require(board == prev_board, f"{name} {expected_frame_id} 无效操作盘面必须回弹为上一帧")
            require(rs["status"] == "playing", f"{name} {expected_frame_id} 无效操作时状态应为 playing")
        else:
            require(rs["reason"] is None, f"{name} {expected_frame_id} 有效操作 reason 应为 null")
            require(rs["moves_left"] == prev_moves - 1, f"{name} {expected_frame_id} 有效操作应扣 1 步")
            require(rs["score"] == prev_score + rs["score_delta"], f"{name} {expected_frame_id} score 与 score_delta 不符")
            require(rs["score_delta"] > 0 and rs["combo"] >= 1, f"{name} {expected_frame_id} 有效操作应得分且 combo>=1")
            if prev_board is not None:
                require(prev_board[from_cell[0]][from_cell[1]] >= 0, f"{name} {expected_frame_id} from 为障碍格")
                require(prev_board[to_cell[0]][to_cell[1]] >= 0, f"{name} {expected_frame_id} to 为障碍格")
                require(abs(from_cell[0] - to_cell[0]) + abs(from_cell[1] - to_cell[1]) == 1, f"{name} {expected_frame_id} 非相邻交换不得 accepted")
                swapped = [row[:] for row in prev_board]
                swapped[from_cell[0]][from_cell[1]], swapped[to_cell[0]][to_cell[1]] = (
                    swapped[to_cell[0]][to_cell[1]],
                    swapped[from_cell[0]][from_cell[1]],
                )
                initial_matches = find_matches(swapped)
                require(len(initial_matches) > 0, f"{name} {expected_frame_id} 交换后无三连却 accepted")
                require(matched_cells[: len(initial_matches)] == initial_matches, f"{name} {expected_frame_id} 首层匹配与盘面不一致")
                require(cascade_steps[0]["cleared"] == len(initial_matches), f"{name} {expected_frame_id} 首层 cleared 不一致")
                require(board != prev_board, f"{name} {expected_frame_id} 有效操作盘面未变化")
            expected_status = "won" if rs["score"] >= rs["target_score"] else ("lost" if rs["moves_left"] == 0 else "playing")
            require(rs["status"] == expected_status, f"{name} {expected_frame_id} status 与分数/步数不符: {rs['status']} != {expected_status}")

        if rs["status"] in {"won", "lost"}:
            terminal_seen = True
            require(index == len(frames) - 1, f"{name} 终局帧 {expected_frame_id} 不是最后一帧")

        prev_board = board
        prev_score = rs["score"]
        prev_moves = rs["moves_left"]
        prev_max_combo = rs["max_combo"]

    require(terminal_seen, f"{name} 最后应有终局帧（won/lost）")
    return frames


def check_03_trajectory_format(root: Path) -> str:
    info = parse_levels(root)
    levels_by_id = {l["id"]: l for l in info["levels"]}
    levels_by_scene = {l["scene_id"]: l for l in info["levels"]}
    total_frames = 0
    for name in sorted(EXPECTED_SESSIONS):
        frames = _validate_trajectory(root, name, levels_by_id, levels_by_scene)
        total_frames += len(frames)
    return f"sessions=2 frames={total_frames} fields=5 keys_ok scene_ok alignment_ok screen_hash_ok"


def check_04_trajectory_metrics(root: Path) -> str:
    info = parse_levels(root)
    levels_by_id = {l["id"]: l for l in info["levels"]}
    levels_by_scene = {l["scene_id"]: l for l in info["levels"]}
    metrics = {}
    for name in sorted(EXPECTED_SESSIONS):
        frames = _validate_trajectory(root, name, levels_by_id, levels_by_scene)
        ts = [f["timestamp_ms"] for f in frames]
        intervals = [b - a for a, b in zip(ts, ts[1:])]
        require(intervals and all(v > 0 for v in intervals), f"{name} 帧间隔应为正")
        invalid = sum(1 for f in frames if not f["result_state"]["accepted"])
        error_rate = invalid / len(frames)
        p95 = p95_nearest_rank(intervals)
        metrics[name] = {
            "frames": len(frames),
            "p95_ms": p95,
            "min_ms": min(intervals),
            "max_ms": max(intervals),
            "invalid": invalid,
            "error_rate": round(error_rate, 4),
            "final_status": frames[-1]["result_state"]["status"],
            "final_score": frames[-1]["result_state"]["score"],
            "max_combo": frames[-1]["result_state"]["max_combo"],
        }
    for name, m in metrics.items():
        require(m["final_status"] in {"won", "lost"}, f"{name} 未有终局状态")
        require(m["error_rate"] <= 0.5, f"{name} 操作错误率过高: {m['error_rate']}")
    parts = [
        f"{name}:frames={m['frames']},p95={m['p95_ms']}ms,invalid={m['invalid']},error_rate={m['error_rate']:.4f},status={m['final_status']}"
        for name, m in metrics.items()
    ]
    return " | ".join(parts)


def check_05_quantity(root: Path) -> str:
    actual = sorted(p.name for p in (root / "trajectory").glob("*.jsonl"))
    readme = (root / "README.md").read_text(encoding="utf-8")
    schema = (root / "trajectory" / "schema.md").read_text(encoding="utf-8")

    def declared(text: str, label: str) -> list[int]:
        nums = [int(x) for x in re.findall(r"(\d+)\s*条会话", text)]
        require(nums, f"{label} 未声明可供量（N 条会话）")
        return nums

    readme_nums = declared(readme, "README.md")
    schema_nums = declared(schema, "trajectory/schema.md")
    require(all(n == len(actual) for n in readme_nums + schema_nums), f"声明的可供量与实际文件数不一致: README={readme_nums}, schema={schema_nums}, actual={len(actual)}")
    for name in EXPECTED_SESSIONS:
        require(name in readme, f"README.md 未列出会话文件 {name}")
        require(name in schema, f"schema.md 未列出会话文件 {name}")
    require(len(actual) == 2, f"实际会话文件数应为 2，实际 {len(actual)}")
    return f"declared_readme={readme_nums[0]} declared_schema={schema_nums[0]} actual_files={len(actual)}"


def parse_review_file(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8")
    parts = re.split(r"^## (REV-\d{2}-\d{3})\s*$", text, flags=re.M)
    require(len(parts) >= 3 and len(parts) % 2 == 1, f"{path.name} 未找到 REV-* 评审条目")
    entries = []
    for i in range(1, len(parts), 2):
        review_id, body = parts[i], parts[i + 1]
        lines = body.splitlines()
        fields: dict[str, str] = {}
        reproduce_steps: list[str] = []
        in_steps = False
        for line in lines:
            m = re.match(r"^- ([a-z_]+):\s*(.*)$", line)
            if m:
                key, value = m.group(1), m.group(2).strip()
                fields[key] = value
                in_steps = key == "reproduce_steps"
                continue
            if in_steps:
                step_match = re.match(r"^\s+\d+\.\s+(.*)$", line)
                if step_match:
                    reproduce_steps.append(step_match.group(1).strip())
                elif line.strip():
                    in_steps = False
        entries.append({"id": review_id, "fields": fields, "reproduce_steps": reproduce_steps})
    return entries


def check_06_review_traceability(root: Path) -> str:
    info = parse_levels(root)
    version = info["version"]
    level_scene_to_id = {l["scene_id"]: l["id"] for l in info["levels"]}

    all_ids: set[str] = set()
    total = 0
    for review_name, session_name in [
        ("review-session-01.md", "session-01-easy.jsonl"),
        ("review-session-02.md", "session-02-hard.jsonl"),
    ]:
        path = root / "review" / review_name
        entries = parse_review_file(path)
        require(entries, f"{review_name} 无评审条目")
        frames = read_jsonl(root / "trajectory" / session_name)
        frame_ids = {f["frame_id"] for f in frames}
        expected_scene = EXPECTED_SESSIONS[session_name]["scene_id"]
        for entry in entries:
            rid = entry["id"]
            require(rid not in all_ids, f"评审 ID 重复: {rid}")
            all_ids.add(rid)
            fields = entry["fields"]
            for key in ["version", "scene_id", "player", "issue", "severity", "source_frames"]:
                require(key in fields and fields[key], f"{rid} 缺少字段 {key}")
            require(fields["version"] == version, f"{rid} version {fields['version']} != {version}")
            require(fields["scene_id"] in level_scene_to_id, f"{rid} scene_id 未在 levels.js 中定义: {fields['scene_id']}")
            require(fields["scene_id"] == expected_scene, f"{rid} scene_id 与会话场景 {expected_scene} 不符")
            require(fields["severity"] in SEVERITIES, f"{rid} severity 非法: {fields['severity']}")
            require("reproduce_steps" in fields, f"{rid} 缺少 reproduce_steps")
            require(len(entry["reproduce_steps"]) >= 2, f"{rid} reproduce_steps 至少 2 步")
            source_frames = fields["source_frames"]
            if not source_frames.startswith("无"):
                for token in re.split(r"[\s,，]+", source_frames):
                    token = token.strip()
                    if not token:
                        continue
                    require(token in frame_ids, f"{rid} source_frames 引用不存在的帧: {token}")
            total += 1

    bug_text = (root / "review" / "bug-repro.md").read_text(encoding="utf-8")
    bug_ids = set(re.findall(r"^## (REV-\d{2}-\d{3})", bug_text, flags=re.M))
    require(bug_ids == all_ids, f"bug-repro.md 条目与评审不一致: 评审={sorted(all_ids)} bug-repro={sorted(bug_ids)}")
    for rid in sorted(all_ids):
        section = re.split(rf"^## {re.escape(rid)}\b", bug_text, flags=re.M)[1]
        section = re.split(r"^## REV-\d{2}-\d{3}", section, flags=re.M)[0]
        require("复现步骤" in section, f"bug-repro.md {rid} 缺少复现步骤")
        require("预期" in section and "实际" in section, f"bug-repro.md {rid} 缺少预期/实际")
    return f"reviews={total} ids={len(all_ids)} version={version} scenes_ok=2 bug_repro_matched={len(bug_ids)}"


def check_07_license(root: Path) -> str:
    text = (root / "LICENSE.md").read_text(encoding="utf-8")
    rows = []
    for line in text.splitlines():
        if not line.startswith("|") or "---" in line or "名称" in line:
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        require(len(cells) == 8, f"LICENSE.md 表格列数应为 8，实际 {len(cells)}: {line[:80]}")
        name, path_cell, category, source, source_url, license_type, allow_modify, allow_train = cells
        rel = path_cell.strip("`")
        rows.append(
            {
                "name": name,
                "path": rel,
                "category": category,
                "source": source,
                "url": source_url,
                "license": license_type,
                "modify": allow_modify,
                "train": allow_train,
            }
        )
    require(rows, "LICENSE.md 未解析到授权表行")
    listing = {row["path"]: row for row in rows}
    require(len(listing) == len(rows), "LICENSE.md 存在重复路径")

    for row in rows:
        require(row["source"].strip(), f"{row['path']} 缺少来源")
        require(row["url"].startswith("https://"), f"{row['path']} 来源 URL 非法: {row['url']}")
        require(row["license"] in {"MIT", "CC0-1.0"}, f"{row['path']} 许可证非法: {row['license']}")
        require(row["modify"] == "是", f"{row['path']} 不允许改写")
        require(row["train"] == "是", f"{row['path']} 不允许 AI 训练与评测")
        require((root / row["path"]).is_file(), f"LICENSE.md 列出的文件不存在: {row['path']}")

    assets = sorted(p.relative_to(root).as_posix() for p in (root / "game" / "assets").iterdir() if p.is_file())
    require(set(assets) <= set(listing), f"未登记素材: {sorted(set(assets) - set(listing))}")
    game_code = sorted(p.relative_to(root).as_posix() for p in (root / "game").glob("*") if p.is_file())
    require(set(game_code) <= set(listing), f"未登记游戏代码: {sorted(set(game_code) - set(listing))}")

    all_files = sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())
    expected_listed = {p for p in all_files if p != "LICENSE.md"}
    missing = sorted(expected_listed - set(listing))
    require(not missing, f"LICENSE.md 漏登记文件: {missing}")
    return f"listed={len(rows)} assets={len(assets)} game_files={len(game_code)} all_covered={len(expected_listed)} unauthorized=0"


CHECKS = [
    ("01/07 目录结构", check_01_structure),
    ("02/07 游戏工程静态可运行性", check_02_game_static),
    ("03/07 轨迹字段与三要素对齐", check_03_trajectory_format),
    ("04/07 轨迹指标与指标口径", check_04_trajectory_metrics),
    ("05/07 可供量声明=实际文件数", check_05_quantity),
    ("06/07 评审版本/场景可定位", check_06_review_traceability),
    ("07/07 授权表覆盖全部素材/代码", check_07_license),
]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="交付物自检（7 项）")
    parser.add_argument("--root", default=None, help="交付包根目录（默认自动定位 casual-puzzle-trajectory）")
    args = parser.parse_args(argv)
    if args.root:
        root = Path(args.root).resolve()
    else:
        candidate = Path.cwd() / "casual-puzzle-trajectory"
        root = candidate.resolve() if candidate.is_dir() else Path(__file__).resolve().parents[1] / "casual-puzzle-trajectory"
    if not (root / "game").is_dir():
        print(f"[FAIL] 交付包根目录无效: {root}")
        return 2

    failures = 0
    for title, fn in CHECKS:
        try:
            detail = fn(root)
            print(f"[PASS] {title}: {detail}")
        except CheckError as exc:
            failures += 1
            print(f"[FAIL] {title}: {exc}")
        except Exception as exc:  # noqa: BLE001
            failures += 1
            print(f"[FAIL] {title}: {type(exc).__name__}: {exc}")

    passed = len(CHECKS) - failures
    if failures == 0:
        print(f"{passed} passed")
        return 0
    print(f"{passed} passed, {failures} failed")
    return 1


if __name__ == "__main__":
    sys.exit(main())
