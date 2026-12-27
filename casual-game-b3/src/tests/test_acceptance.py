"""验收标准 1–4 的自动化断言（交付结构 / 运行与对齐 / 可供量 / 来源授权）。"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

from src.config import DEFAULTS, load_settings
from src.game_scene import STATE_SEQUENCE, GameScene, load_scenarios
from src.version import VERSION

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "evidence"


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _run_headless(
    out_dir: Path, scenario: str = "all", extra_env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    env = {key: value for key, value in os.environ.items() if not key.startswith("B3_")}
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        [
            sys.executable,
            "main.py",
            "--headless",
            "--scenario",
            scenario,
            "--evidence-out",
            str(out_dir),
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def _markdown_tables(text: str) -> list[tuple[list[str], list[list[str]]]]:
    tables: list[tuple[list[str], list[list[str]]]] = []
    lines = text.splitlines()
    index = 0
    while index < len(lines):
        if lines[index].strip().startswith("|"):
            block: list[str] = []
            while index < len(lines) and lines[index].strip().startswith("|"):
                block.append(lines[index].strip())
                index += 1
            if len(block) >= 2 and re.fullmatch(r"\|[\s:|-]+\|", block[1]):
                header = [cell.strip() for cell in block[0].strip("|").split("|")]
                rows = []
                for line in block[2:]:
                    cells = [cell.strip() for cell in line.strip("|").split("|")]
                    if cells and any(cells):
                        rows.append(cells)
                tables.append((header, rows))
            continue
        index += 1
    return tables


def test_project_layout_and_format_docs_complete():
    # 验收标准 1：一套可运行工程材料 + 结构/格式说明
    required = [
        "README.md",
        "DESIGN_DRAFT.md",
        "ASSETS_LICENSE.md",
        "CHANGELOG.md",
        "LICENSE",
        "VERSION",
        "requirements.txt",
        "main.py",
        "src/__init__.py",
        "src/main.py",
        "src/config.py",
        "src/version.py",
        "src/board_controller.py",
        "src/match_resolver.py",
        "src/input_recorder.py",
        "src/game_scene.py",
        "src/playtest_review.py",
        "src/evidence_writer.py",
        "src/renderer.py",
        "assets/levels.json",
        "assets/tileset.json",
        "assets/logo.svg",
        "evidence/trajectory_level_01_sprout.json",
        "evidence/trajectory_level_02_blossom.json",
        "evidence/trajectory_level_03_harvest.json",
        "evidence/playtest_reviews.json",
        "evidence/version_scenario_map.json",
        "evidence/run_summary.json",
    ]
    for rel in required:
        assert (ROOT / rel).is_file(), f"缺少交付文件: {rel}"

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for heading in ("目录结构", "格式说明", "关联规则", "可供量", "环境变量配置", "验收标准"):
        assert heading in readme, f"README 缺少章节: {heading}"
    # 格式说明表覆盖 源码/素材/版本历史/设计草案/轨迹/评审/授权
    for marker in (
        "src/",
        "assets/",
        "CHANGELOG.md",
        "DESIGN_DRAFT.md",
        "evidence/trajectory_*.json",
        "evidence/playtest_reviews.json",
        "ASSETS_LICENSE.md",
    ):
        assert marker in readme, f"README 格式说明未覆盖: {marker}"
    tables = _markdown_tables(readme)
    assert any(any("格式" in cell for cell in header) for header, _ in tables), "README 缺少格式说明表"


def test_design_draft_covers_game_and_evidence_formats():
    draft = (ROOT / "DESIGN_DRAFT.md").read_text(encoding="utf-8")
    for keyword in (
        "三连消除",
        "状态机",
        "launch",
        "playing",
        "result",
        "exit",
        "op_seq",
        "timestamp_ms",
        "screen",
        "action",
        "result",
        "playtest_reviews",
        "bug_repros",
        "level_01_sprout",
        "level_02_blossom",
        "level_03_harvest",
    ):
        assert keyword in draft, f"设计草案缺少: {keyword}"


def test_game_runs_headless_all_scenarios_exit_code_and_outputs(tmp_path):
    # 验收标准 2：工程能运行
    out = tmp_path / "all"
    proc = _run_headless(out)
    assert proc.returncode == 0, proc.stderr
    assert f"B3 Match v{VERSION}" in proc.stdout
    assert "error_rate=0.0" in proc.stdout

    expected = {
        "trajectory_level_01_sprout.json",
        "trajectory_level_02_blossom.json",
        "trajectory_level_03_harvest.json",
        "playtest_reviews.json",
        "version_scenario_map.json",
        "run_summary.json",
    }
    assert {p.name for p in out.iterdir()} == expected

    summary = _json(out / "run_summary.json")
    assert summary["version"] == VERSION
    assert summary["starts"] == 3
    assert summary["errors"] == 0
    assert summary["error_rate"] == 0.0
    assert summary["total_frames"] > 0
    assert summary["total_moves"] > 0
    assert summary["counts"] == {"projects": 1, "scenarios": 3, "reviews": 6}
    assert sum(summary["outcomes"].values()) == 3

    single = tmp_path / "single"
    proc_single = _run_headless(single, scenario="level_02_blossom")
    assert proc_single.returncode == 0, proc_single.stderr
    trajectories = sorted(p.name for p in single.glob("trajectory_*.json"))
    assert trajectories == ["trajectory_level_02_blossom.json"]

    unknown = _run_headless(tmp_path / "unknown", scenario="no_such_level")
    assert unknown.returncode == 2
    assert "未知场景" in unknown.stderr

    listing = subprocess.run(
        [sys.executable, "main.py", "--list-scenarios"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert listing.returncode == 0
    for name in ("level_01_sprout", "level_02_blossom", "level_03_harvest"):
        assert name in listing.stdout


def test_game_scene_state_machine_transitions():
    settings = load_settings({})
    scene = GameScene(settings, VERSION, load_scenarios())
    for scenario in scene.scenarios:
        run = scene.run_scenario(scenario)
        frames = run.trajectory["frames"]
        states = [frame["state"] for frame in frames]
        assert states[0] == "launch"
        assert states[1] == "playing"
        assert states[-2] == "result"
        assert states[-1] == "exit"
        assert all(state == "playing" for state in states[2:-2])
        compressed: list[str] = []
        for state in states:
            if not compressed or compressed[-1] != state:
                compressed.append(state)
        assert compressed == list(STATE_SEQUENCE)
        assert [frame["op_seq"] for frame in frames] == list(range(len(frames)))
        assert [frame["timestamp_ms"] for frame in frames] == [
            i * settings.frame_interval_ms for i in range(len(frames))
        ]
        assert run.moves == sum(
            1 for frame in frames if frame["action"]["type"] == "swap"
        )
        result_frame = frames[-2]
        assert result_frame["result"]["outcome"] == run.outcome
        assert result_frame["result"]["score"] == run.score
        assert (run.outcome == "win") == (run.score >= run.target_score)


def test_trajectory_three_elements_aligned():
    settings = load_settings({})
    size = settings.board_size
    color_count = settings.color_count
    scenarios = {item["name"]: item for item in load_scenarios()}

    for trajectory_path in sorted(EVIDENCE.glob("trajectory_*.json")):
        payload = _json(trajectory_path)
        scenario_name = trajectory_path.stem.removeprefix("trajectory_")
        assert payload["version"] == VERSION
        assert payload["scenario"] == scenario_name
        assert scenario_name in scenarios
        frames = payload["frames"]
        assert payload["frame_count"] == len(frames) > 0
        assert payload["frame_interval_ms"] == settings.frame_interval_ms

        score_total = 0
        operation_seen = False
        previous_screen: list[list[int | None]] | None = None
        for index, frame in enumerate(frames):
            for key in (
                "version",
                "scenario",
                "op_seq",
                "timestamp_ms",
                "state",
                "action",
                "screen",
                "result",
            ):
                assert key in frame, f"{scenario_name} 帧 {index} 缺少字段 {key}"
            assert frame["version"] == VERSION
            assert frame["scenario"] == scenario_name
            assert frame["op_seq"] == index
            assert frame["timestamp_ms"] == index * settings.frame_interval_ms
            assert frame["state"] in STATE_SEQUENCE
            assert isinstance(frame["action"], dict) and "type" in frame["action"]
            assert frame["result"] is not None
            screen = frame["screen"]
            assert len(screen) == size and all(len(row) == size for row in screen)
            for row in screen:
                for value in row:
                    assert value is None or 0 <= value < color_count

            if frame["action"]["type"] == "swap":
                assert frame["state"] == "playing"
                before = frame["screen_before"]
                assert len(before) == size and all(len(row) == size for row in before)
                assert previous_screen is not None
                assert before == previous_screen, f"{scenario_name} op_seq={index} 画面未对齐"
                assert frame["action"]["from"] and frame["action"]["to"]
                assert frame["action"]["move_index"] >= 1
                result = frame["result"]
                assert result["accepted"] is True
                assert result["cleared"] >= 3
                assert result["cascades"] >= 1
                assert result["score_delta"] > 0
                assert result["score_total"] == score_total + result["score_delta"]
                assert len(result["steps"]) == result["cascades"]
                score_total = result["score_total"]
                operation_seen = True
            else:
                assert frame["action"]["type"] == "state_transition"
                assert frame["action"]["to"] == frame["state"]

            for row in screen:
                assert all(value is not None for value in row)
            previous_screen = screen
        assert operation_seen, f"{scenario_name} 没有任何操作帧"


def test_review_locates_version_scenario_and_frame():
    reviews_doc = _json(EVIDENCE / "playtest_reviews.json")
    assert reviews_doc["version"] == VERSION
    reviews = reviews_doc["reviews"]
    assert reviews_doc["review_count"] == len(reviews) == 6
    assert len({review["review_id"] for review in reviews}) == 6

    trajectories: dict[str, dict[str, Any]] = {}
    for scenario in load_scenarios():
        name = scenario["name"]
        trajectories[name] = _json(EVIDENCE / f"trajectory_{name}.json")

    for review in reviews:
        assert review["version"] == VERSION
        scenario = review["scenario"]
        assert scenario in trajectories
        frames = trajectories[scenario]["frames"]
        ref = review["reference_frame"]
        matches = [frame for frame in frames if frame["op_seq"] == ref["op_seq"]]
        assert len(matches) == 1
        frame = matches[0]
        assert frame["version"] == review["version"]
        assert frame["scenario"] == scenario
        assert frame["op_seq"] == ref["op_seq"]
        assert frame["timestamp_ms"] == ref["timestamp_ms"]
        assert frame["action"] == ref["action"]
        assert frame["state"] == "playing"
        assert frame["action"]["type"] == "swap"


def test_playtest_reviews_include_evaluation_issues_and_bug_repros():
    reviews = _json(EVIDENCE / "playtest_reviews.json")["reviews"]
    trajectories = {
        review["scenario"]: _json(EVIDENCE / f"trajectory_{review['scenario']}.json")
        for review in reviews
    }
    bug_scenarios: set[str] = set()
    for review in reviews:
        assert isinstance(review["rating"], int) and 1 <= review["rating"] <= 5
        assert isinstance(review["comment"], str) and review["comment"].strip()
        assert "合成测试玩家" in review["tester"]["display_name"]
        assert isinstance(review["issues"], list)
        assert isinstance(review["bug_repros"], list)
        scenario = review["scenario"]
        frames = trajectories[scenario]["frames"]
        op_seqs = {frame["op_seq"] for frame in frames}
        for issue in review["issues"]:
            assert issue["severity"] in {"info", "minor", "major", "blocker"}
            assert issue["summary"]
            assert issue["version"] == VERSION
            assert issue["scenario"] == scenario
            assert issue["op_seq"] in op_seqs
        for bug in review["bug_repros"]:
            bug_scenarios.add(scenario)
            assert bug["bug_id"]
            assert bug["version"] == VERSION
            assert bug["scenario"] == scenario
            assert bug["op_seq"] in op_seqs
            assert isinstance(bug["steps"], list) and len(bug["steps"]) >= 3
            assert bug["expected"] and bug["actual"]
            assert any(issue.get("bug_id") == bug["bug_id"] for issue in review["issues"])
    assert bug_scenarios == {scenario["name"] for scenario in load_scenarios()}


def test_evidence_committed_matches_fresh_run(tmp_path):
    fresh = tmp_path / "fresh"
    proc = _run_headless(fresh)
    assert proc.returncode == 0, proc.stderr
    committed_files = sorted(p.name for p in EVIDENCE.iterdir() if p.is_file())
    fresh_files = sorted(p.name for p in fresh.iterdir() if p.is_file())
    assert committed_files == fresh_files
    for name in committed_files:
        assert (EVIDENCE / name).read_bytes() == (fresh / name).read_bytes(), name


def test_available_quantity_matches_actual_counts():
    # 验收标准 3：写明可供量且与目录实际计数一致
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert re.search(r"可运行游戏工程[：:]\s*1\s*套", readme)
    assert re.search(r"关卡场景[：:]\s*3\s*个", readme)
    assert re.search(r"试玩评审[：:]\s*6\s*条", readme)
    assert re.search(r"同类可供量[：:]\s*1\s*套", readme)

    scenarios = load_scenarios()
    assert len(scenarios) == 3
    trajectories = list(EVIDENCE.glob("trajectory_*.json"))
    assert len(trajectories) == 3
    reviews = _json(EVIDENCE / "playtest_reviews.json")["reviews"]
    assert len(reviews) == 6
    assert len(reviews) == 2 * len(scenarios)

    version_map = _json(EVIDENCE / "version_scenario_map.json")
    assert version_map["counts"] == {"projects": 1, "scenarios": 3, "reviews": 6}
    assert len(version_map["scenarios"]) == 3
    summary = _json(EVIDENCE / "run_summary.json")
    assert summary["counts"] == {"projects": 1, "scenarios": 3, "reviews": 6}


def test_version_scenario_map_covers_all_scenarios_and_reviews():
    version_map = _json(EVIDENCE / "version_scenario_map.json")
    assert version_map["version"] == VERSION
    assert version_map["project"] == "casual-game-b3"
    reviews = {
        review["review_id"]: review
        for review in _json(EVIDENCE / "playtest_reviews.json")["reviews"]
    }
    scenario_names = [item["name"] for item in load_scenarios()]
    mapped_names = [item["name"] for item in version_map["scenarios"]]
    assert mapped_names == scenario_names
    for item in version_map["scenarios"]:
        assert (EVIDENCE / item["trajectory_file"]).is_file()
        assert len(item["review_ids"]) == 2
        for review_id in item["review_ids"]:
            assert review_id in reviews
            assert reviews[review_id]["scenario"] == item["name"]
            assert reviews[review_id]["version"] == version_map["version"]


def test_assets_license_complete_and_permits_training_rewrite():
    # 验收标准 4：附来源与授权说明
    text = (ROOT / "ASSETS_LICENSE.md").read_text(encoding="utf-8")
    tables = _markdown_tables(text)
    asset_table = next(
        (table for table in tables if any("素材文件" in cell for cell in table[0])),
        None,
    )
    assert asset_table is not None, "ASSETS_LICENSE.md 缺少素材授权表"
    header, rows = asset_table
    for column in ("素材文件", "作者", "来源", "许可证", "允许训练", "允许改写"):
        assert any(column in cell for cell in header), f"授权表缺少列: {column}"
    assert rows, "授权表没有数据行"

    index = {column: header.index(column) for column in ("素材文件", "作者", "来源", "许可证", "允许训练", "允许改写")}
    covered: list[str] = []
    for row in rows:
        assert len(row) >= len(header)
        for column in ("素材文件", "作者", "来源", "许可证", "允许训练", "允许改写"):
            assert row[index[column]].strip(), f"授权表列 {column} 为空: {row}"
        assert "是" in row[index["允许训练"]] or "允许" in row[index["允许训练"]]
        assert "否" not in row[index["允许训练"]]
        assert "是" in row[index["允许改写"]] or "允许" in row[index["允许改写"]]
        assert "否" not in row[index["允许改写"]]
        covered.append(row[index["素材文件"]])

    asset_files = [path for path in (ROOT / "assets").iterdir() if path.is_file()]
    assert asset_files
    for asset in asset_files:
        rel = asset.relative_to(ROOT).as_posix()
        assert any(rel == item or rel.startswith(item) for item in covered), f"素材未列入授权表: {rel}"
    assert any(item.startswith("src/") for item in covered)
    assert any(item.startswith("evidence/") for item in covered)


def test_no_real_user_data_or_secrets_in_deliverables():
    assert not (ROOT / "TASK.md").exists()
    forbidden = [
        re.compile(r"AKIA[0-9A-Z]{16}"),
        re.compile(r"sk-[A-Za-z0-9]{20,}"),
        re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
        re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"),
        re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    ]
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if any(part in {"__pycache__", ".pytest_cache"} for part in path.parts):
            continue
        if path.suffix not in {".py", ".md", ".json", ".toml", ".txt", ".svg", ".yml", ".yaml"}:
            continue
        text = path.read_text(encoding="utf-8")
        for pattern in forbidden:
            match = pattern.search(text)
            assert match is None, f"{path.relative_to(ROOT)} 命中敏感模式: {match.group(0)}"


def test_version_changelog_links_scenarios_and_matches_evidence():
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    assert version == VERSION
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert re.search(rf"\|\s*{re.escape(version)}\s*\|\s*[0-9a-f]{{7,40}}\s*\|", changelog), (
        "CHANGELOG 需包含版本号与真实提交哈希"
    )
    scenario_names = [item["name"] for item in load_scenarios()]
    for name in scenario_names:
        assert name in changelog
    for evidence_file in EVIDENCE.glob("trajectory_*.json"):
        assert _json(evidence_file)["version"] == version
    assert _json(EVIDENCE / "run_summary.json")["version"] == version
    assert _json(EVIDENCE / "version_scenario_map.json")["version"] == version
