"""订单 16712：B3 多人联机·游玩轨迹·专家 #07700 交付验收测试。

覆盖四条验收标准：
1. 交付一套「多人联机·游玩轨迹」材料并附结构/格式说明；
2. 工程能运行 / 轨迹三要素可对齐 / 评审可定位到版本场景；
3. 写明可供量；
4. 附来源与授权说明。
"""

from __future__ import annotations

import ast
import csv
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PKG = REPO_ROOT / "b3_mp_trajectory_07700"
TRAJECTORY = PKG / "trajectory"
REVIEW = PKG / "review"
META = PKG / "meta"
PROJECT = PKG / "project"


def _clean_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    import os

    env = {k: v for k, v in os.environ.items() if not k.startswith("B3_")}
    if extra:
        env.update(extra)
    return env


def _run(
    args: list[str],
    cwd: Path,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        cwd=str(cwd),
        env=env if env is not None else _clean_env(),
        capture_output=True,
        text=True,
        check=False,
    )


def _read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames is not None
        return list(reader.fieldnames), list(reader)


def _result_payload() -> dict:
    return json.loads((TRAJECTORY / "result_log.json").read_text(encoding="utf-8"))


def _parse_version_history() -> set[str]:
    text = (META / "version_history.md").read_text(encoding="utf-8")
    return set(re.findall(r"^\|\s*(v\d+(?:\.\d+)*)\s*\|", text, re.MULTILINE))


def _parse_scene_ids() -> set[str]:
    text = (META / "scene_map.md").read_text(encoding="utf-8")
    return set(re.findall(r"^\|\s*(lobby|room|match)\s*\|", text, re.MULTILINE))


def _parse_review_entries() -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []
    for path in sorted(REVIEW.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        parts = re.split(r"^##\s+((?:PT|BUG)-\d+)\s*$", text, flags=re.MULTILINE)
        # parts = [preamble, id1, body1, id2, body2, ...]
        for index in range(1, len(parts), 2):
            entry_id = parts[index].strip()
            body = parts[index + 1]
            fields: dict[str, str] = {"_file": path.name, "_id": entry_id}
            for line in body.splitlines():
                match = re.match(r"^\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*$", line)
                if not match:
                    continue
                key = match.group(1).strip()
                value = match.group(2).strip()
                if key in {"字段", "---"}:
                    continue
                fields[key] = value
            entries.append(fields)
    return entries


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_package_contains_required_artifacts_and_structure_doc() -> None:
    required_dirs = [
        PROJECT,
        TRAJECTORY,
        REVIEW,
        META,
        PROJECT / "sim",
        PROJECT / "UnityProject" / "Assets" / "Scripts",
    ]
    for directory in required_dirs:
        assert directory.is_dir(), f"缺少目录: {directory.relative_to(REPO_ROOT)}"

    required_files = [
        PKG / "README.md",
        PKG / "STRUCTURE.md",
        PKG / "SOURCES.md",
        PKG / "LICENSE.md",
        PKG / "requirements.txt",
        PROJECT / "simulator.py",
        PROJECT / "sim" / "config.py",
        PROJECT / "sim" / "engine.py",
        PROJECT / "sim" / "run.py",
        PROJECT / "UnityProject" / "Assets" / "Scripts" / "GameManager.cs",
        PROJECT / "UnityProject" / "Assets" / "Scripts" / "PlayerController.cs",
        PROJECT / "UnityProject" / "Assets" / "Scripts" / "ResultLogger.cs",
        TRAJECTORY / "frame_log.csv",
        TRAJECTORY / "input_log.csv",
        TRAJECTORY / "result_log.json",
        TRAJECTORY / "align_check.py",
        REVIEW / "playtest_report.md",
        REVIEW / "bug_repro.md",
        META / "version_history.md",
        META / "scene_map.md",
        META / "seed.json",
    ]
    for path in required_files:
        assert path.is_file(), f"缺少文件: {path.relative_to(REPO_ROOT)}"
        assert path.stat().st_size > 0, f"空文件: {path.relative_to(REPO_ROOT)}"

    structure = (PKG / "STRUCTURE.md").read_text(encoding="utf-8")
    for token in [
        "project/",
        "trajectory/",
        "review/",
        "meta/",
        "对齐规则",
        "match_id",
        "timestamp_ms",
        "scene_id",
        "player_id",
        "key",
        "event_type",
        "version",
        "可供量",
    ]:
        assert token in structure, f"STRUCTURE.md 缺少: {token}"

    payload = _result_payload()
    assert len(payload["results"]) == 10
    for item in payload["results"]:
        players = item["players"]
        assert len(players) == 4, f"{item['match_id']} 玩家数不是 4"
        assert len({player["client_id"] for player in players}) == 4


def test_structure_doc_fields_match_actual_log_headers() -> None:
    structure = (PKG / "STRUCTURE.md").read_text(encoding="utf-8")
    frame_fields, _ = _read_csv(TRAJECTORY / "frame_log.csv")
    input_fields, _ = _read_csv(TRAJECTORY / "input_log.csv")
    for field in frame_fields + input_fields:
        assert f"`{field}`" in structure, f"STRUCTURE.md 未说明字段: {field}"

    payload = _result_payload()
    first = payload["results"][0]
    for field in [
        "match_id",
        "winner",
        "score",
        "duration_ms",
        "version",
        "result_status",
    ]:
        assert f"`{field}`" in structure, f"STRUCTURE.md 未说明结果字段: {field}"
        assert field in first

    scenes = _parse_scene_ids()
    assert scenes == {"lobby", "room", "match"}
    _, frame_rows = _read_csv(TRAJECTORY / "frame_log.csv")
    assert {row["scene_id"] for row in frame_rows} == scenes


def test_unity_project_scripts_define_required_behaviors() -> None:
    scripts = PROJECT / "UnityProject" / "Assets" / "Scripts"
    game_manager = (scripts / "GameManager.cs").read_text(encoding="utf-8")
    player_controller = (scripts / "PlayerController.cs").read_text(encoding="utf-8")
    result_logger = (scripts / "ResultLogger.cs").read_text(encoding="utf-8")

    assert "MatchStage.Lobby" in game_manager
    assert "MatchStage.Room" in game_manager
    assert "MatchStage.Match" in game_manager
    assert "ResultLogger.WriteResult" in game_manager
    assert "version_history.md" in game_manager

    assert "frame_log.csv" in player_controller
    assert "input_log.csv" in player_controller
    assert "OnInputEvent" in player_controller
    assert "RecordFrame" in player_controller

    for field in ["match_id", "winner", "score", "duration_ms", "version"]:
        assert field in result_logger


def test_simulator_runs_end_to_end_and_is_deterministic(tmp_path: Path) -> None:
    out_dirs = [tmp_path / f"run-{index}" for index in range(10)]
    for out_dir in out_dirs:
        proc = _run(
            [sys.executable, "project/simulator.py", "--output-dir", str(out_dir)],
            cwd=PKG,
        )
        assert proc.returncode == 0, proc.stdout + proc.stderr
        assert "SIM_OK" in proc.stdout
        assert "matches=10" in proc.stdout
        assert "players_per_match=4" in proc.stdout
        assert "scenes=3" in proc.stdout
        assert "frames=18000" in proc.stdout
        assert "inputs=360" in proc.stdout

    first = out_dirs[0]
    baseline = {
        name: _sha256(first / name)
        for name in ("frame_log.csv", "input_log.csv", "result_log.json")
    }
    consistent = 0
    for out_dir in out_dirs[1:]:
        same = all(
            _sha256(out_dir / name) == baseline[name]
            for name in baseline
        )
        consistent += 1 if same else 0
    assert consistent == len(out_dirs) - 1, "10 次重跑结果日志不一致"

    for name in ("frame_log.csv", "input_log.csv", "result_log.json"):
        assert _sha256(first / name) == _sha256(TRAJECTORY / name), (
            f"模拟器默认输出与已提交 {name} 不一致"
        )


def test_config_env_override_works_and_tunables_live_in_seed_json(
    tmp_path: Path,
) -> None:
    out_dir = tmp_path / "two-matches"
    proc = _run(
        [sys.executable, "project/simulator.py"],
        cwd=PKG,
        env=_clean_env(
            {
                "B3_MATCHES": "2",
                "B3_SEED": "1234",
                "B3_OUTPUT_DIR": str(out_dir),
            }
        ),
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "matches=2" in proc.stdout
    assert "frames=3600" in proc.stdout
    assert "inputs=72" in proc.stdout
    assert "seed=1234" in proc.stdout

    # 参数由 seed.json/环境变量承载，代码中不出现这些可调默认值。
    seed = json.loads((META / "seed.json").read_text(encoding="utf-8"))
    assert seed["seed"] == 7700
    assert seed["matches"] == 10
    assert seed["align_tolerance_ms"] == 5

    sources_to_scan = [
        PROJECT / "sim" / "engine.py",
        PROJECT / "sim" / "run.py",
        TRAJECTORY / "align_check.py",
    ]
    for path in sources_to_scan:
        text = path.read_text(encoding="utf-8")
        tree = ast.parse(text)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant):
                if isinstance(node.value, int) and not isinstance(node.value, bool):
                    assert node.value not in {7700, 18000, 360}, (
                        f"{path.name} 硬编码了可调数字: {node.value}"
                    )
                if isinstance(node.value, str):
                    value = node.value.strip()
                    assert value not in {"7700", "v1.0.0", "18000", "360"}, (
                        f"{path.name} 硬编码了可调字符串: {value}"
                    )
                    assert not value.startswith("/"), (
                        f"{path.name} 含绝对路径字面量: {value}"
                    )
                    assert not re.match(r"^[A-Za-z]:\\\\", value), (
                        f"{path.name} 含盘符绝对路径字面量: {value}"
                    )


def test_align_check_passes_on_committed_trajectory() -> None:
    proc = _run([sys.executable, "trajectory/align_check.py"], cwd=PKG)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    line = proc.stdout.strip().splitlines()[-1]
    assert line.startswith("ALIGN_OK"), line
    match = re.search(
        r"max_error_ms=(\d+) tolerance_ms=(\d+) frames=(\d+) inputs=(\d+) matches=(\d+)",
        line,
    )
    assert match is not None, line
    max_error, tolerance, frames, inputs, matches = (int(x) for x in match.groups())
    assert tolerance == 5
    assert max_error <= tolerance
    assert frames == 18000
    assert inputs == 360
    assert matches == 10


def test_align_check_detects_misalignment_over_tolerance(tmp_path: Path) -> None:
    traj = tmp_path / "trajectory"
    traj.mkdir()
    for name in ("frame_log.csv", "input_log.csv", "result_log.json"):
        shutil.copy2(TRAJECTORY / name, traj / name)

    input_path = traj / "input_log.csv"
    lines = input_path.read_text(encoding="utf-8").splitlines()
    header = lines[0].split(",")
    ts_index = header.index("timestamp_ms")
    parts = lines[1].split(",")
    parts[ts_index] = str(int(parts[ts_index]) + 50)
    lines[1] = ",".join(parts)
    input_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    proc = _run(
        [
            sys.executable,
            "trajectory/align_check.py",
            "--trajectory-dir",
            str(traj),
        ],
        cwd=PKG,
    )
    assert proc.returncode == 1
    assert "ALIGN_FAIL" in proc.stdout
    assert "tolerance_ms=5" in proc.stdout


def test_align_check_reports_missing_version(tmp_path: Path) -> None:
    traj = tmp_path / "trajectory"
    traj.mkdir()
    for name in ("frame_log.csv", "input_log.csv", "result_log.json"):
        shutil.copy2(TRAJECTORY / name, traj / name)

    result_path = traj / "result_log.json"
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    payload["results"][0]["version"] = "v9.9.9"
    result_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    proc = _run(
        [
            sys.executable,
            "trajectory/align_check.py",
            "--trajectory-dir",
            str(traj),
        ],
        cwd=PKG,
    )
    assert proc.returncode == 1
    assert "VERSION_MISSING" in proc.stdout
    assert "match_id=M-0001" in proc.stdout
    assert "version=v9.9.9" in proc.stdout


def test_result_log_consistency_and_version_anchor() -> None:
    payload = _result_payload()
    versions = _parse_version_history()
    scenes = _parse_scene_ids()
    seed = json.loads((META / "seed.json").read_text(encoding="utf-8"))
    expected_duration = seed["frames_per_scene"] * len(seed["scenes"]) * seed["frame_interval_ms"]
    _, frame_rows = _read_csv(TRAJECTORY / "frame_log.csv")
    frames_by_match: dict[str, int] = {}
    for row in frame_rows:
        frames_by_match[row["match_id"]] = frames_by_match.get(row["match_id"], 0) + 1

    statuses: set[str] = set()
    for item in payload["results"]:
        assert item["version"] == seed["version"]
        assert item["version"] in versions
        assert set(item["scene_ids"]) == scenes
        assert item["duration_ms"] == expected_duration
        assert item["result_status"] == "completed"
        statuses.add(item["result_status"])
        best = max(
            item["players"],
            key=lambda p: (p["score"], -int(p["player_id"].split("-")[1])),
        )
        assert item["winner"] == best["player_id"]
        assert item["score"] == best["score"]
        assert item["winner_client_id"] == best["client_id"]
        assert frames_by_match[item["match_id"]] == 4 * 450
    assert statuses == {"completed"}


def test_review_entries_locate_to_version_and_scene() -> None:
    entries = _parse_review_entries()
    assert len(entries) == 6, f"评审条目应为 6 条，实际 {len(entries)}"
    files = [entry["_file"] for entry in entries]
    assert files.count("playtest_report.md") == 3
    assert files.count("bug_repro.md") == 3

    versions = _parse_version_history()
    scenes = _parse_scene_ids()
    payload = _result_payload()
    result_ids = {item["match_id"] for item in payload["results"]}
    result_versions = {item["version"] for item in payload["results"]}
    frame_by_match: dict[str, set[str]] = {}
    _, frame_rows = _read_csv(TRAJECTORY / "frame_log.csv")
    for row in frame_rows:
        frame_by_match.setdefault(row["match_id"], set()).add(row["scene_id"])

    for entry in entries:
        entry_id = entry["_id"]
        assert "版本号" in entry, f"{entry_id} 缺少版本号"
        assert "场景 ID" in entry, f"{entry_id} 缺少场景 ID"
        assert "对局 ID" in entry, f"{entry_id} 缺少对局 ID"
        version = entry["版本号"]
        scene_id = entry["场景 ID"]
        match_id = entry["对局 ID"]
        assert version in versions, f"{entry_id} 版本不在 version_history"
        assert version in result_versions, f"{entry_id} 版本不在 result_log"
        assert scene_id in scenes, f"{entry_id} 场景不在 scene_map"
        assert match_id in result_ids, f"{entry_id} 对局 ID 不存在"
        assert scene_id in frame_by_match.get(match_id, set()), (
            f"{entry_id} 场景不在该对局帧日志中"
        )
        if entry["_file"] == "bug_repro.md":
            assert entry.get("复现步骤"), f"{entry_id} 缺少复现步骤"
        if entry["_file"] == "playtest_report.md":
            assert entry.get("评价"), f"{entry_id} 缺少评价"
            assert entry.get("问题描述"), f"{entry_id} 缺少问题描述"


def test_available_quantity_matches_actual_trajectory_and_review() -> None:
    payload = _result_payload()
    _, frame_rows = _read_csv(TRAJECTORY / "frame_log.csv")
    _, input_rows = _read_csv(TRAJECTORY / "input_log.csv")
    entries = _parse_review_entries()
    scenes = _parse_scene_ids()
    scene_ids_in_frames = {row["scene_id"] for row in frame_rows}
    assert scene_ids_in_frames == scenes

    actual = {
        "对局": len(payload["results"]),
        "场景": len(scene_ids_in_frames),
        "帧记录": len(frame_rows),
        "输入事件": len(input_rows),
        "评审问题": len(entries),
    }
    assert actual == {
        "对局": 10,
        "场景": 3,
        "帧记录": 18000,
        "输入事件": 360,
        "评审问题": 6,
    }

    for doc_name in ("README.md", "STRUCTURE.md"):
        text = (PKG / doc_name).read_text(encoding="utf-8")
        for label, expected in actual.items():
            match = re.search(
                rf"^\|\s*{label}\s*\|\s*(\d+)\s*(?:局|幕|行|条)?\s*\|",
                text,
                re.MULTILINE,
            )
            assert match is not None, f"{doc_name} 可供量表缺少 {label}"
            assert int(match.group(1)) == expected, (
                f"{doc_name} {label} 声明 {match.group(1)} != 实际 {expected}"
            )


def test_sources_covers_every_deliverable_file() -> None:
    sources = (PKG / "SOURCES.md").read_text(encoding="utf-8")
    for path in sorted(PKG.rglob("*")):
        if not path.is_file():
            continue
        if any(part in {"__pycache__", ".pytest_cache"} for part in path.parts):
            continue
        if path.suffix in {".pyc", ".pyo"}:
            continue
        rel = path.relative_to(REPO_ROOT).as_posix()
        assert rel in sources, f"SOURCES.md 未列出: {rel}"

    for token in ["虚构", "无生产数据", "无有效凭证", "无个人隐私", "第三方", "MIT"]:
        assert token in sources, f"SOURCES.md 缺少声明: {token}"

    forbidden = [
        re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
        re.compile(r"AKIA[0-9A-Z]{16}"),
        re.compile(r"sk-[A-Za-z0-9]{20,}"),
    ]
    for path in sorted(PKG.rglob("*")):
        if not path.is_file() or path.suffix in {".pyc", ".pyo"}:
            continue
        if any(part == "__pycache__" for part in path.parts):
            continue
        content = path.read_text(encoding="utf-8")
        for pattern in forbidden:
            assert pattern.search(content) is None, (
                f"{path.relative_to(REPO_ROOT)} 命中敏感模式 {pattern.pattern}"
            )


def test_license_allows_ai_training_eval_and_rewrite() -> None:
    license_text = (PKG / "LICENSE.md").read_text(encoding="utf-8")
    for token in [
        "MIT License",
        "AI model training",
        "AI model evaluation",
        "modification",
        "rewriting",
        "AI 模型训练",
        "AI 模型评测",
        "改写",
        "虚构",
    ]:
        assert token in license_text, f"LICENSE.md 缺少授权声明: {token}"

    sources = (PKG / "SOURCES.md").read_text(encoding="utf-8")
    assert sources.count("MIT（允许训练/评测/改写）") >= 25
