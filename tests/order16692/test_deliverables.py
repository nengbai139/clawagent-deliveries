"""订单 16692 交付物测试：休闲小品·游玩轨迹（困难）。

覆盖 4 条验收标准：
1. 交付一套「休闲小品·游玩轨迹」材料并附结构/格式说明；
2. 工程能运行 / 轨迹三要素可对齐 / 评审可定位到版本场景；
3. 写明可供量；
4. 附来源与授权说明。
"""

from __future__ import annotations

import functools
import http.server
import json
import math
import re
import shutil
import subprocess
import sys
import threading
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT / "casual-puzzle-trajectory"
VERIFIER = ROOT / "scripts" / "verify_deliverables.py"
SMOKE = ROOT / "tests" / "order16692" / "engine_smoke.mjs"

SESSION_SCENES = {
    "session-01-easy.jsonl": {"scene_id": "S-H01", "level_id": "hard-01", "review": "review-session-01.md"},
    "session-02-hard.jsonl": {"scene_id": "S-H03", "level_id": "hard-03", "review": "review-session-02.md"},
}
FRAME_KEYS = ["frame_id", "timestamp_ms", "operation", "result_state", "scene_id"]
RESULT_KEYS = [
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


# --------------------------------------------------------------------- 辅助
def parse_levels() -> dict:
    src = (PKG / "game" / "levels.js").read_text(encoding="utf-8")
    version = re.search(r"var VERSION = '([^']+)'", src).group(1)
    ids = re.findall(r"\bid:\s*'([^']+)'", src)
    scenes = re.findall(r"\bscene_id:\s*'([^']+)'", src)
    diffs = re.findall(r"\bdifficulty:\s*'([^']+)'", src)
    limits = [int(x) for x in re.findall(r"\bmove_limit:\s*(\d+)", src)]
    targets = [int(x) for x in re.findall(r"\btarget_score:\s*(\d+)", src)]
    obstacles = [json.loads(x) for x in re.findall(r"\bobstacles:\s*(\[[^\n]*\])", src)]
    seeds = [int(x) for x in re.findall(r"\bseed:\s*(\d+)", src)]
    levels = []
    for i in range(3):
        levels.append(
            {
                "id": ids[i],
                "scene_id": scenes[i],
                "difficulty": diffs[i],
                "move_limit": limits[i],
                "target_score": targets[i],
                "obstacles": [tuple(p) for p in obstacles[i]],
                "seed": seeds[i],
            }
        )
    return {"version": version, "levels": levels}


def read_jsonl(name: str) -> list[dict]:
    path = PKG / "trajectory" / name
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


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


def run_node(script: Path, *args: str, cwd: Path = ROOT) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["node", str(script), *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        timeout=60,
    )


def parse_review_entries(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8")
    parts = re.split(r"^## (REV-\d{2}-\d{3})\s*$", text, flags=re.M)
    entries = []
    for i in range(1, len(parts), 2):
        rid, body = parts[i], parts[i + 1]
        fields: dict[str, str] = {}
        steps: list[str] = []
        in_steps = False
        for line in body.splitlines():
            m = re.match(r"^- ([a-z_]+):\s*(.*)$", line)
            if m:
                fields[m.group(1)] = m.group(2).strip()
                in_steps = m.group(1) == "reproduce_steps"
                continue
            if in_steps:
                step = re.match(r"^\s+\d+\.\s+(.*)$", line)
                if step:
                    steps.append(step.group(1).strip())
                elif line.strip():
                    in_steps = False
        entries.append({"id": rid, "fields": fields, "steps": steps})
    return entries


def parse_license_rows() -> list[dict]:
    rows = []
    for line in (PKG / "LICENSE.md").read_text(encoding="utf-8").splitlines():
        if not line.startswith("|") or "---" in line or "名称" in line:
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        assert len(cells) == 8, f"LICENSE 表格列数错误: {line}"
        name, path_cell, category, source, url, lic, modify, train = cells
        rows.append(
            {
                "name": name,
                "path": path_cell.strip("`"),
                "category": category,
                "source": source,
                "url": url,
                "license": lic,
                "modify": modify,
                "train": train,
            }
        )
    return rows


# ------------------------------------------------------- 验收标准 1：材料 + 结构/格式
def test_deliverable_tree_and_format_docs():
    required = [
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
    for rel in required:
        path = PKG / rel
        assert path.is_file(), f"缺少交付物 {rel}"
        assert path.stat().st_size > 0, f"交付物为空 {rel}"

    assets = sorted((PKG / "game" / "assets").iterdir())
    assert len([p for p in assets if p.is_file()]) == 12
    assert len(list((PKG / "game" / "assets").glob("*.svg"))) == 8
    assert len(list((PKG / "game" / "assets").glob("*.wav"))) == 4

    readme = (PKG / "README.md").read_text(encoding="utf-8")
    for needle in [
        "v1.0.0",
        "casual-puzzle-trajectory/",
        "game/index.html",
        "game/game.js",
        "game/levels.js",
        "trajectory/schema.md",
        "review/review-session-01.md",
        "review/review-session-02.md",
        "LICENSE.md",
        "python3 -m http.server 8000",
        "http://127.0.0.1:8000/game/index.html",
        "可供量：**2 条会话**",
    ]:
        assert needle in readme, f"README.md 缺少结构/格式/启动说明: {needle}"

    for rel in ["DESIGN.md", "CHANGELOG.md"]:
        text = (PKG / rel).read_text(encoding="utf-8")
        assert "v1.0.0" in text, f"{rel} 缺少版本号 v1.0.0"
        assert text.strip(), f"{rel} 为空"
    changelog = (PKG / "CHANGELOG.md").read_text(encoding="utf-8")
    for rid in ["REV-01-001", "REV-01-002", "REV-01-003", "REV-02-001", "REV-02-002"]:
        assert rid in changelog, f"CHANGELOG 未记录已知问题 {rid}"


def test_trajectory_schema_documents_field_contract():
    schema = (PKG / "trajectory" / "schema.md").read_text(encoding="utf-8")
    for field in FRAME_KEYS:
        assert f"`{field}`" in schema, f"schema.md 未定义 {field}"
    for phrase in [
        "每行一个合法 JSON 对象",
        "画面",
        "操作",
        "结果",
        "三要素对齐",
        "严格递增",
        "100 次帧间隔升序第 95 位",
        "无效操作数 / 总操作数",
        "精确相等",
        "scene_id",
        "可供量",
        "2 条会话",
        "screen_hash",
    ]:
        assert phrase in schema, f"schema.md 缺少口径说明: {phrase}"


# ------------------------------------------------------- 验收标准 2：工程能运行
def test_game_levels_define_three_hard_levels():
    info = parse_levels()
    levels = info["levels"]
    assert info["version"] == "v1.0.0"
    assert len(levels) == 3
    assert [l["move_limit"] for l in levels] == [18, 15, 12]
    targets = [l["target_score"] for l in levels]
    assert targets == sorted(targets) and len(set(targets)) == 3
    assert [l["scene_id"] for l in levels] == ["S-H01", "S-H02", "S-H03"]
    assert [l["id"] for l in levels] == ["hard-01", "hard-02", "hard-03"]
    assert all(l["difficulty"] == "hard" for l in levels)
    assert all(l["seed"] > 0 for l in levels)
    assert len({l["seed"] for l in levels}) == 3
    for level in levels:
        assert 1 <= len(level["obstacles"]) <= 8
        for r, c in level["obstacles"]:
            assert 0 <= r < 8 and 0 <= c < 8


def test_level_parameters_live_only_in_config_carrier():
    """配置载体扫描（等价 AST 检查）：关卡数字只出现在 levels.js，引擎不写死。"""
    levels_src = (PKG / "game" / "levels.js").read_text(encoding="utf-8")
    js = (PKG / "game" / "game.js").read_text(encoding="utf-8")
    recorder = (PKG / "tools" / "record_trajectories.mjs").read_text(encoding="utf-8")

    for literal in ["6014", "6079", "7122", "900", "1100", "1350"]:
        assert literal in levels_src, f"配置载体 levels.js 缺少参数 {literal}"
        assert literal not in js, f"关卡参数硬编码进 game.js: {literal}"
        assert literal not in recorder, f"关卡参数硬编码进录制脚本: {literal}"
    for ref in ["this.level.move_limit", "this.level.target_score", "this.level.seed"]:
        assert ref in js, f"game.js 未从关卡配置读取 {ref}"
    assert "level.obstacles" in js, "game.js 未从关卡配置读取 level.obstacles"
    assert "var VERSION = 'v1.0.0'" in js
    assert "var VERSION = 'v1.0.0'" in levels_src
    assert "COMBO_STEP = 0.5" in js
    assert "BASE_POINTS_PER_TILE = 10" in js
    # 修改 levels.js 后无需构建/重启服务（静态文件重载即生效）；回滚值见 README 场景表
    readme = (PKG / "README.md").read_text(encoding="utf-8")
    for value in ["18", "15", "12", "900", "1100", "1350", "6014", "6079", "7122"]:
        assert f"`{value}`" in readme or f"| {value} |" in readme, f"README 场景表缺少回滚值 {value}"


def test_game_engine_runs_match3_combo_moves_and_records_frames():
    result = run_node(SMOKE)
    assert result.returncode == 0, f"engine smoke 失败:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    payload = json.loads(result.stdout.strip().splitlines()[-1])
    assert payload["ok"] is True
    assert payload["version"] == "v1.0.0"
    cascade = payload["cascade"]
    assert cascade["score_delta"] == 75
    assert cascade["combo"] == 2
    assert [s["multiplier"] for s in cascade["steps"]] == [1, 1.5]
    assert [s["points"] for s in cascade["steps"]] == [30, 45]
    assert cascade["cleared"] == 6
    assert cascade["moves_left"] == 17
    assert payload["invalid_reasons"] == ["obstacle", "not_adjacent", "out_of_bounds", "no_match"]
    assert [l["scene_id"] for l in payload["levels"]] == ["S-H01", "S-H02", "S-H03"]
    for level in payload["levels"]:
        assert level["status"] == "won"
        assert level["score"] >= level["target_score"]
        assert level["moves_left"] >= 0
        assert level["turns"] > 0
        assert level["max_combo"] >= 1
    assert payload["loss"]["status"] == "lost"
    assert payload["loss"]["moves_left"] == 0
    assert payload["timestamps"] == [500, 501, 600]


def test_game_html_entrypoint_serves_from_static_server_without_external_deps():
    html = (PKG / "game" / "index.html").read_text(encoding="utf-8")
    css = (PKG / "game" / "styles.css").read_text(encoding="utf-8")
    js = (PKG / "game" / "game.js").read_text(encoding="utf-8")

    refs = re.findall(r'(?:src|href)=["\']([^"\']+)["\']', html)
    assert refs == ["styles.css", "levels.js", "game.js"]
    for ref in refs:
        assert (PKG / "game" / ref).is_file()
        assert not re.match(r"^(?:https?:)?//", ref)
    assert "http://" not in css and "https://" not in css
    assert "http://" not in js and "https://" not in js
    assert html.index("levels.js") < html.index("game.js")
    assert 'id="board-canvas"' in html
    assert re.search(r'<canvas[^>]*width="480"[^>]*height="480"', html)
    js_ids = set(re.findall(r"getElementById\('([^']+)'\)", js))
    html_ids = set(re.findall(r'id="([^"]+)"', html))
    assert js_ids <= html_ids, f"JS 引用了不存在的 DOM id: {sorted(js_ids - html_ids)}"

    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A002
            return

    handler = functools.partial(QuietHandler, directory=str(PKG))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        base = f"http://127.0.0.1:{port}"
        expectations = {
            "/game/index.html": "board-canvas",
            "/game/styles.css": ".board-wrap",
            "/game/levels.js": "S-H01",
            "/game/game.js": "recordFrame",
            "/game/assets/tile-amber.svg": "<svg",
            "/trajectory/session-01-easy.jsonl": '"frame_id":"F0001"',
        }
        for path, needle in expectations.items():
            with urllib.request.urlopen(base + path, timeout=5) as response:
                assert response.status == 200, path
                body = response.read().decode("utf-8")
                assert needle in body, f"{path} 内容缺少 {needle}"
        with urllib.request.urlopen(base + "/game/assets/sfx-swap.wav", timeout=5) as response:
            assert response.status == 200
            wav = response.read()
            assert wav[:4] == b"RIFF" and len(wav) > 1000
    finally:
        server.shutdown()
        server.server_close()


def test_trajectories_align_three_elements_and_screen_hash():
    info = parse_levels()
    levels_by_id = {l["id"]: l for l in info["levels"]}
    for name, meta in SESSION_SCENES.items():
        frames = read_jsonl(name)
        level = levels_by_id[meta["level_id"]]
        assert len(frames) >= 10
        prev_board = None
        prev_score = 0
        prev_moves = level["move_limit"]
        prev_ts = -1
        for idx, frame in enumerate(frames):
            fid = f"F{idx + 1:04d}"
            assert list(frame.keys()) == FRAME_KEYS, f"{name} {fid} 顶层字段错误"
            assert frame["frame_id"] == fid
            assert isinstance(frame["timestamp_ms"], int) and frame["timestamp_ms"] >= 0
            assert frame["timestamp_ms"] > prev_ts
            prev_ts = frame["timestamp_ms"]
            assert frame["scene_id"] == meta["scene_id"]
            op = frame["operation"]
            assert list(op.keys()) == ["type", "from", "to"] and op["type"] == "swap"
            assert all(isinstance(v, int) and 0 <= v < 8 for v in op["from"] + op["to"])
            rs = frame["result_state"]
            assert all(key in rs for key in RESULT_KEYS)
            assert rs["level_id"] == meta["level_id"]
            assert rs["target_score"] == level["target_score"]
            assert rs["status"] in {"playing", "won", "lost"}
            board = rs["board"]
            assert len(board) == 8 and all(len(row) == 8 for row in board)
            assert all(isinstance(v, int) and -1 <= v <= 5 for row in board for v in row)
            obstacles = {(r, c) for r in range(8) for c in range(8) if board[r][c] == -1}
            assert obstacles == set(level["obstacles"])
            assert rs["screen_hash"] == screen_hash(board, rs["score"], rs["moves_left"], rs["status"])
            assert rs["cleared"] == len(rs["matched_cells"])
            assert len(rs["cascade_steps"]) == rs["combo"]
            for step_no, step in enumerate(rs["cascade_steps"], start=1):
                multiplier = 1 + 0.5 * (step_no - 1)
                assert step["combo"] == step_no
                assert abs(step["multiplier"] - multiplier) < 1e-9
                assert step["points"] == round(step["cleared"] * 10 * multiplier)

            if not rs["accepted"]:
                assert rs["reason"] in {"out_of_bounds", "obstacle", "not_adjacent", "no_match", "game_over"}
                assert rs["score_delta"] == 0 and rs["cleared"] == 0 and rs["combo"] == 0
                assert rs["score"] == prev_score and rs["moves_left"] == prev_moves
                if prev_board is not None:
                    assert board == prev_board, f"{name} {fid} 无效操作未回弹"
            else:
                assert rs["reason"] is None
                assert rs["moves_left"] == prev_moves - 1
                assert rs["score"] == prev_score + rs["score_delta"] > prev_score
                assert rs["combo"] >= 1
                if prev_board is not None:
                    fr, fc = op["from"]
                    tr, tc = op["to"]
                    assert abs(fr - tr) + abs(fc - tc) == 1
                    assert prev_board[fr][fc] >= 0 and prev_board[tr][tc] >= 0
                    swapped = [row[:] for row in prev_board]
                    swapped[fr][fc], swapped[tr][tc] = swapped[tr][tc], swapped[fr][fc]
                    initial = find_matches(swapped)
                    assert initial, f"{name} {fid} 有效交换后无三连"
                    assert rs["matched_cells"][: len(initial)] == initial
                    assert rs["cascade_steps"][0]["cleared"] == len(initial)
                    assert board != prev_board
                expected_status = "won" if rs["score"] >= rs["target_score"] else ("lost" if rs["moves_left"] == 0 else "playing")
                assert rs["status"] == expected_status
            if rs["status"] in {"won", "lost"}:
                assert idx == len(frames) - 1
            prev_board = board
            prev_score = rs["score"]
            prev_moves = rs["moves_left"]
        assert frames[-1]["result_state"]["status"] == "won"
        assert frames[-1]["result_state"]["score"] >= level["target_score"]


def test_trajectories_reproduce_from_engine_and_repro_script_passes(tmp_path):
    result = run_node(PKG / "tools" / "record_trajectories.mjs", "--out", str(tmp_path), cwd=ROOT)
    assert result.returncode == 0, f"录制脚本失败: {result.stderr}"
    summaries = [json.loads(line) for line in result.stdout.strip().splitlines()]
    assert [s["file"] for s in summaries] == ["session-01-easy.jsonl", "session-02-hard.jsonl"]
    assert [s["frames"] for s in summaries] == [19, 13]
    assert [s["invalid_ops"] for s in summaries] == [2, 1]
    assert [s["status"] for s in summaries] == ["won", "won"]
    for name in SESSION_SCENES:
        assert (tmp_path / name).read_bytes() == (PKG / "trajectory" / name).read_bytes(), f"{name} 不可逐字节复现"

    repro = run_node(PKG / "review" / "repro.mjs", cwd=ROOT)
    assert repro.returncode == 0, f"repro.mjs 失败: {repro.stderr}"
    lines = {}
    for line in repro.stdout.strip().splitlines():
        key, _, payload = line.partition(" ")
        lines[key] = json.loads(payload)
    assert lines["[REPLAY]"] == {"session_01_frames": 19, "session_02_frames": 13, "replay_matches": True}
    assert lines["[REV-01-001]"]["obstacle_branch_has_feedback"] is False
    assert lines["[REV-01-002]"] == {
        "frame": "F0004",
        "accepted": False,
        "reason": "no_match",
        "board_unchanged": True,
    }
    assert lines["[REV-01-003]"]["status"] == "won"
    assert lines["[REV-01-003]"]["score"] == 910
    assert lines["[REV-01-003]"]["margin"] == 10
    assert lines["[REV-01-003]"]["moves_left"] == 1
    assert lines["[REV-01-003]"]["effective_moves"] == 17
    assert lines["[REV-02-001]"]["max_combo"] == 6
    assert lines["[REV-02-001]"]["overlay_has_max_combo"] is False
    assert lines["[REV-02-002]"]["export_filename"] == "trajectory-S-H03.jsonl"
    assert lines["[REV-02-002]"]["filename_has_version"] is False


def test_reviews_locate_version_and_scene():
    info = parse_levels()
    version = info["version"]
    scenes = {l["scene_id"] for l in info["levels"]}
    all_ids: set[str] = set()
    expected_counts = {"review-session-01.md": 3, "review-session-02.md": 2}
    for review_name, session_name in [
        ("review-session-01.md", "session-01-easy.jsonl"),
        ("review-session-02.md", "session-02-hard.jsonl"),
    ]:
        entries = parse_review_entries(PKG / "review" / review_name)
        assert len(entries) == expected_counts[review_name]
        frames = read_jsonl(session_name)
        frame_ids = {f["frame_id"] for f in frames}
        scene = SESSION_SCENES[session_name]["scene_id"]
        for entry in entries:
            rid = entry["id"]
            assert rid not in all_ids
            all_ids.add(rid)
            fields = entry["fields"]
            for key in ["version", "scene_id", "player", "issue", "severity", "source_frames"]:
                assert fields.get(key), f"{rid} 缺字段 {key}"
            assert fields["version"] == version
            assert fields["scene_id"] == scene
            assert fields["scene_id"] in scenes
            assert fields["severity"] in {"blocker", "major", "minor", "suggestion"}
            assert fields.get("reproduce_steps") == ""
            assert len(entry["steps"]) >= 2, f"{rid} reproduce_steps 至少 2 步"
            if not fields["source_frames"].startswith("无"):
                for token in re.split(r"[\s,，]+", fields["source_frames"]):
                    if token.strip():
                        assert token.strip() in frame_ids, f"{rid} 引用不存在的帧 {token}"
    assert len(all_ids) == 5

    bug_text = (PKG / "review" / "bug-repro.md").read_text(encoding="utf-8")
    bug_ids = set(re.findall(r"^## (REV-\d{2}-\d{3})", bug_text, flags=re.M))
    assert bug_ids == all_ids
    for rid in sorted(all_ids):
        section = re.split(rf"^## {re.escape(rid)}", bug_text, flags=re.M)[1]
        section = re.split(r"^## REV-\d{2}-\d{3}", section, flags=re.M)[0]
        assert "复现步骤" in section
        assert "预期" in section and "实际" in section
    # bug-repro 的原始输出与 repro.mjs 实测一致
    for needle in [
        '"replay_matches":true',
        '"margin":10',
        '"max_combo":6',
        '"overlay_has_max_combo":false',
        '"filename_has_version":false',
    ]:
        assert needle in bug_text


# ------------------------------------------------------- 验收标准 3：可供量
def test_available_quantity_matches_trajectory_file_count():
    files = sorted(p.name for p in (PKG / "trajectory").glob("*.jsonl"))
    assert files == ["session-01-easy.jsonl", "session-02-hard.jsonl"]
    count = len(files)
    assert count == 2
    for rel in ["README.md", "trajectory/schema.md"]:
        text = (PKG / rel).read_text(encoding="utf-8")
        numbers = [int(x) for x in re.findall(r"(\d+)\s*条会话", text)]
        assert numbers, f"{rel} 未声明可供量"
        assert all(n == count for n in numbers), f"{rel} 声明可供量 {numbers} != 实际 {count}"
        for name in files:
            assert name in text, f"{rel} 未列出 {name}"
    readme = (PKG / "README.md").read_text(encoding="utf-8")
    assert "可供量：**2 条会话**" in readme
    assert "`trajectory/*.jsonl` 文件数 = 2" in readme


# ------------------------------------------------------- 验收标准 4：来源与授权
def test_license_lists_every_asset_with_training_permission():
    rows = parse_license_rows()
    by_path = {row["path"]: row for row in rows}
    assert len(by_path) == len(rows), "LICENSE 表格存在重复路径"

    assets = sorted(p.relative_to(PKG).as_posix() for p in (PKG / "game" / "assets").iterdir() if p.is_file())
    assert len(assets) == 12
    assert set(assets) <= set(by_path), f"未登记素材: {sorted(set(assets) - set(by_path))}"
    game_files = sorted(p.relative_to(PKG).as_posix() for p in (PKG / "game").glob("*") if p.is_file())
    assert set(game_files) <= set(by_path), f"未登记游戏代码: {sorted(set(game_files) - set(by_path))}"

    all_files = sorted(p.relative_to(PKG).as_posix() for p in PKG.rglob("*") if p.is_file())
    expected = set(all_files) - {"LICENSE.md"}
    assert expected <= set(by_path), f"LICENSE 漏登记: {sorted(expected - set(by_path))}"

    for row in rows:
        assert row["source"].strip(), f"{row['path']} 缺来源"
        assert row["url"].startswith("https://"), f"{row['path']} 来源 URL 非法: {row['url']}"
        assert row["license"] in {"MIT", "CC0-1.0"}, f"{row['path']} 许可证非法: {row['license']}"
        assert row["modify"] == "是", f"{row['path']} 不允许改写"
        assert row["train"] == "是", f"{row['path']} 不允许 AI 训练与评测"
        assert (PKG / row["path"]).is_file(), f"LICENSE 列出的文件不存在: {row['path']}"

    for asset in assets:
        assert by_path[asset]["category"] in {"图像素材", "音频素材"}
        assert by_path[asset]["license"] == "CC0-1.0"
    license_text = (PKG / "LICENSE.md").read_text(encoding="utf-8")
    assert "MIT" in license_text and "CC0-1.0" in license_text
    assert "AI 模型训练与评测" in license_text
    assert "不含第三方素材" in license_text and "有效凭证" in license_text and "个人隐私" in license_text


# ------------------------------------------------------- 交付自检脚本
def test_verify_deliverables_reports_seven_passed():
    result = subprocess.run(
        [sys.executable, str(VERIFIER), "--root", "casual-puzzle-trajectory"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, f"verifier 失败:\n{result.stdout}\n{result.stderr}"
    lines = [line for line in result.stdout.strip().splitlines() if line.strip()]
    assert len([line for line in lines if line.startswith("[PASS]")]) == 7
    assert not any(line.startswith("[FAIL]") for line in lines)
    assert lines[-1] == "7 passed"

    from_pkg = subprocess.run(
        [sys.executable, "../scripts/verify_deliverables.py", "--root", "."],
        cwd=str(PKG),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert from_pkg.returncode == 0, f"包目录内运行 verifier 失败:\n{from_pkg.stdout}\n{from_pkg.stderr}"
    assert from_pkg.stdout.strip().splitlines()[-1] == "7 passed"


def test_verify_deliverables_rejects_tampered_trajectory(tmp_path):
    copy = tmp_path / "casual-puzzle-trajectory"
    shutil.copytree(PKG, copy)
    target = copy / "trajectory" / "session-01-easy.jsonl"
    lines = target.read_text(encoding="utf-8").splitlines()
    frame = json.loads(lines[1])
    frame["timestamp_ms"] = json.loads(lines[0])["timestamp_ms"]  # 破坏严格递增
    lines[1] = json.dumps(frame, ensure_ascii=False, separators=(",", ":"))
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = subprocess.run(
        [sys.executable, str(VERIFIER), "--root", str(copy)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 1
    assert "[FAIL]" in result.stdout
    assert "7 passed" not in result.stdout.splitlines()[-1]
    assert "timestamp_ms" in result.stdout
