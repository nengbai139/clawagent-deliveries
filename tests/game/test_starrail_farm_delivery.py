"""订单 #16653 · starrail-farm 可运行游戏工程交付测试。

覆盖 4 条验收标准：
1. 交付一套「独立中型项目·可运行游戏工程」材料并附结构/格式说明；
2. 工程能运行 / 轨迹三要素可对齐 / 评审可定位到版本场景；
3. 写明可供量；
4. 附来源与授权说明。
"""

from __future__ import annotations

import csv
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
DELIVERY_ROOT = REPO_ROOT / "starrail-farm"


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


verify_delivery = _load_module("verify_delivery", REPO_ROOT / "scripts" / "verify_delivery.py")
asset_generator = _load_module(
    "generate_starrail_farm_assets", REPO_ROOT / "scripts" / "generate_starrail_farm_assets.py"
)


def _write_fake_godot(path: Path, body: str) -> Path:
    path.write_text("#!/bin/sh\n" + body, encoding="utf-8")
    path.chmod(0o755)
    return path


OK_BODY = (
    'if [ -n "$FAKE_GODOT_LOG" ]; then echo "$@" >> "$FAKE_GODOT_LOG"; fi\n'
    'echo "STARRAIL_FARM_READY scenes=5 seeds=3 scripts=8"\n'
    'echo "SMOKE_OK checks=7 scenes=5 scripts=8 gold=47"\n'
    "exit 0\n"
)


@pytest.fixture()
def fake_godot(tmp_path: Path) -> Path:
    return _write_fake_godot(tmp_path / "fake_godot.sh", OK_BODY)


# ============================================================ 验收标准 1：结构与格式说明
def test_delivery_structure_and_format_doc_complete():
    result = verify_delivery.check_structure(DELIVERY_ROOT)
    assert result.ok, result.details

    readme = (DELIVERY_ROOT / "README.md").read_text(encoding="utf-8")
    for section in ("目录结构", "快速开始", "轨迹 CSV 列定义", "评审对齐方式", "可供量"):
        assert section in readme

    scenes = sorted(p.stem for p in (DELIVERY_ROOT / "GodotProject" / "Scenes").glob("*.tscn"))
    assert scenes == ["Farm", "HUD", "Main", "Quest", "Shop"]
    scripts = sorted(p.stem for p in (DELIVERY_ROOT / "GodotProject" / "Scripts").glob("*.gd"))
    assert scripts == [
        "CropSystem",
        "GameState",
        "Inventory",
        "PlayerController",
        "QuestSystem",
        "SeedData",
        "ShopSystem",
        "TrajectoryRecorder",
    ]
    assert len(list((DELIVERY_ROOT / "Trajectories").glob("*.csv"))) == 3
    assert (DELIVERY_ROOT / "Design" / "draft.md").is_file()
    assert (DELIVERY_ROOT / "History" / "CHANGELOG.md").is_file()
    assert (DELIVERY_ROOT / "LICENSE.sources.md").is_file()
    assert (DELIVERY_ROOT / "Reviews" / "review_log.md").is_file()


def test_godot_project_declares_4_2_and_references_all_scenes_scripts():
    result = verify_delivery.check_project_config(DELIVERY_ROOT)
    assert result.ok, result.details

    project_text = (DELIVERY_ROOT / "GodotProject" / "project.godot").read_text(encoding="utf-8")
    assert 'config/features=PackedStringArray("4.2"' in project_text
    assert 'run/main_scene="res://Scenes/Main.tscn"' in project_text

    project_dir = DELIVERY_ROOT / "GodotProject"
    for scene_file in (project_dir / "Scenes").glob("*.tscn"):
        for ref in re.findall(r'path="res://([^"]+)"', scene_file.read_text(encoding="utf-8")):
            assert (project_dir / ref).is_file(), f"{scene_file.name} -> {ref}"

    # 工程为纯离线 GDScript：脚本里不得出现网络请求 / 外部进程调用
    for script_file in (project_dir / "Scripts").glob("*.gd"):
        source = script_file.read_text(encoding="utf-8")
        for forbidden in ("HTTPRequest", "HTTPClient", "OS.execute", "http://", "https://"):
            assert forbidden not in source, f"{script_file.name} contains {forbidden}"


# ============================================================ 验收标准 2：工程能运行 / 轨迹对齐 / 评审可定位
def test_trajectories_three_sessions_align_without_empty_cells():
    result = verify_delivery.check_trajectories(DELIVERY_ROOT)
    assert result.ok, result.details
    assert any("alignment_rate=100.0%" in line for line in result.details)

    markers = {
        "session_01.csv": ({"plant", "harvest"}, {"growing", "harvested"}),
        "session_02.csv": ({"shop"}, {"bought", "sold"}),
        "session_03.csv": ({"quest"}, {"quest_progress", "quest_done"}),
    }
    for name, (need_actions, need_statuses) in markers.items():
        path = DELIVERY_ROOT / "Trajectories" / name
        with path.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.reader(handle))
        assert rows[0] == ["timestamp", "frame", "action", "result_status"]
        data = rows[1:]
        assert len(data) >= 15
        prev_ts = None
        prev_frame = None
        actions: set[str] = set()
        statuses: set[str] = set()
        for row in data:
            assert len(row) == 4 and all(cell.strip() != "" for cell in row)
            ts = float(row[0])
            frame = int(row[1])
            if prev_ts is not None:
                assert ts > prev_ts
            if prev_frame is not None:
                assert frame > prev_frame
            prev_ts, prev_frame = ts, frame
            assert row[2] in verify_delivery.VALID_ACTIONS
            assert row[3] in verify_delivery.VALID_RESULT_STATUS
            actions.add(row[2])
            statuses.add(row[3])
        assert need_actions.issubset(actions)
        assert need_statuses.issubset(statuses)


def test_trajectory_recorder_implementation_guards_empty_fields_and_appends():
    source = (
        DELIVERY_ROOT / "GodotProject" / "Scripts" / "TrajectoryRecorder.gd"
    ).read_text(encoding="utf-8")
    for required in (
        'HEADER := "timestamp,frame,action,result_status"',
        "Engine.get_process_frames()",
        "Time.get_ticks_msec()",
        "current_action",
        "result_status",
        "empty_field",
        "last_write_failed = true",
        "unknown_result_status",
        "FileAccess.READ_WRITE",
        "seek_end()",
        "FileAccess.WRITE",
        "_file.store_line(\",\".join([timestamp, frame, action, status]))",
        "func record_sample() -> bool:",
    ):
        assert required in source, f"TrajectoryRecorder.gd missing: {required}"

    player = (
        DELIVERY_ROOT / "GodotProject" / "Scripts" / "PlayerController.gd"
    ).read_text(encoding="utf-8")
    assert "func handle_action(action: String) -> bool:" in player
    assert "recorder.set_action(action)" in player
    assert "return false" in player  # 无效输入不记录


def test_review_log_six_entries_locatable_to_version_and_scene():
    result = verify_delivery.check_reviews(DELIVERY_ROOT)
    assert result.ok, result.details
    assert any("entries=6" in line and "locate_rate=100.0%" in line for line in result.details)

    changelog = (DELIVERY_ROOT / "History" / "CHANGELOG.md").read_text(encoding="utf-8")
    tags = set(re.findall(r"^##\s*\[?(v\d+\.\d+\.\d+)\]?", changelog, re.MULTILINE))
    assert len(tags) == 5

    review_text = (DELIVERY_ROOT / "Reviews" / "review_log.md").read_text(encoding="utf-8")
    table_rows = []
    for line in review_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("|") and not re.match(r"^\|[\s:|-]+\|$", stripped):
            table_rows.append([cell.strip() for cell in stripped.strip("|").split("|")])
    assert table_rows[0] == ["Bug 编号", "评审者", "问题", "复现步骤", "版本号", "场景名"]
    data_rows = table_rows[1:]
    assert len(data_rows) == 6
    bug_ids = [row[0] for row in data_rows]
    assert len(set(bug_ids)) == 6
    scene_names = {p.stem for p in (DELIVERY_ROOT / "GodotProject" / "Scenes").glob("*.tscn")}
    for row in data_rows:
        assert all(cell != "" for cell in row)
        assert row[4] in tags, f"version {row[4]} not in changelog tags"
        assert row[5] in scene_names, f"scene {row[5]} not in scenes"


def test_runtime_check_runs_three_cold_starts_and_reports_median(fake_godot: Path, tmp_path: Path, monkeypatch):
    log_path = tmp_path / "godot_calls.log"
    monkeypatch.setenv("FAKE_GODOT_LOG", str(log_path))
    result = verify_delivery.check_runtime(DELIVERY_ROOT, godot=str(fake_godot), cold_starts=3)
    assert result.ok, result.details

    joined = " ".join(result.details)
    assert "cold_starts=3" in joined
    assert "ok_runs=3" in joined
    assert "median_ms=" in joined and "median_ms=none" not in joined

    calls = log_path.read_text(encoding="utf-8").splitlines()
    assert len(calls) == 3
    for line in calls:
        assert "--headless" in line
        assert "--path" in line
        assert line.endswith("--smoke-test")


def test_runtime_check_fails_when_smoke_test_fails(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("FAKE_GODOT_LOG", raising=False)
    failing = _write_fake_godot(
        tmp_path / "failing_godot.sh",
        'echo "STARRAIL_FARM_READY scenes=5 seeds=3 scripts=8"\n'
        'echo "SMOKE_FAIL crop_plant"\n'
        "exit 1\n",
    )
    result = verify_delivery.check_runtime(DELIVERY_ROOT, godot=str(failing), cold_starts=1)
    assert not result.ok
    joined = " ".join(result.details)
    assert "run 1" in joined and "SMOKE_FAIL" in joined
    assert "GodotProject/Scenes/Main.tscn" in joined

    missing = verify_delivery.check_runtime(DELIVERY_ROOT, godot=str(tmp_path / "no-such-godot"), cold_starts=1)
    assert not missing.ok
    assert any("godot executable not found" in line for line in missing.details)


def _real_godot_available() -> bool:
    raw = os.environ.get("GODOT_BIN", "")
    if not raw:
        return False
    return Path(raw).is_file() or shutil.which(raw) is not None


@pytest.mark.skipif(
    not _real_godot_available(),
    reason="未设置有效的 GODOT_BIN（真实 Godot 4.2 可执行文件）",
)
def test_real_godot_4_2_headless_smoke():
    result = verify_delivery.check_runtime(
        DELIVERY_ROOT,
        godot=os.environ["GODOT_BIN"],
        cold_starts=3,
        timeout=120.0,
    )
    assert result.ok, result.details
    joined = " ".join(result.details)
    assert "ok_runs=3" in joined
    assert "median_ms=" in joined and "median_ms=none" not in joined


# ============================================================ 验收标准 3：可供量
def test_readme_declares_supply_quantity_one_plus_three():
    result = verify_delivery.check_supply_quantity(DELIVERY_ROOT)
    assert result.ok, result.details
    readme = (DELIVERY_ROOT / "README.md").read_text(encoding="utf-8")
    assert "可供量" in readme
    assert "1+3" in readme
    assert "标品" in readme and "1 套" in readme
    assert "同结构可再造" in readme and "3 套" in readme
    assert "3.2 天" in readme


# ============================================================ 验收标准 4：来源与授权
def test_license_sources_cover_every_file_and_allow_training_rewriting():
    result = verify_delivery.check_license(DELIVERY_ROOT)
    assert result.ok, result.details

    files = set(verify_delivery._delivery_files(DELIVERY_ROOT))
    header, rows = verify_delivery._parse_markdown_table(DELIVERY_ROOT / "LICENSE.sources.md")
    assert header == ["文件", "来源", "许可证", "可否训练", "可否改写"]
    listed = {verify_delivery._clean_cell(row[0]) for row in rows}
    assert listed == files
    assert len(rows) == len(files)

    for row in rows:
        file_rel, source, license_name, train, rewrite = row[:5]
        assert (DELIVERY_ROOT / verify_delivery._clean_cell(file_rel)).is_file()
        assert verify_delivery._clean_cell(source) != ""
        assert verify_delivery._clean_cell(license_name) != ""
        assert verify_delivery._is_allowed(train), f"{file_rel}: train={train}"
        assert verify_delivery._is_allowed(rewrite), f"{file_rel}: rewrite={rewrite}"


def test_generate_assets_is_deterministic_and_offline(tmp_path: Path):
    generated_root = tmp_path / "starrail-farm"
    written = asset_generator.generate(generated_root)
    assert len(written) == 8  # 2 PNG + 3 WAV + 3 CSV

    for path in written:
        rel = path.relative_to(generated_root)
        committed = DELIVERY_ROOT / rel
        assert committed.is_file(), f"missing committed file {rel}"
        assert path.read_bytes() == committed.read_bytes(), f"not deterministic: {rel}"

    seed_source = (
        DELIVERY_ROOT / "GodotProject" / "Scripts" / "SeedData.gd"
    ).read_text(encoding="utf-8")
    assert "（虚构）" in seed_source
    assert len(re.findall(r'^\t"[a-z_]+": \{', seed_source, re.MULTILINE)) == 3
    for forbidden in ("FileAccess", "DirAccess", "HTTPRequest", "load("):
        assert forbidden not in seed_source


# ============================================================ 参数载体 & 校验脚本
def test_parameters_are_named_constants_not_magic_numbers():
    expected = {
        "GodotProject/Scripts/TrajectoryRecorder.gd": ("SAMPLE_INTERVAL_SECONDS", "0.5"),
        "GodotProject/Scripts/CropSystem.gd": ("WATER_LIMIT_SECONDS", "30.0"),
        "GodotProject/Scripts/ShopSystem.gd": ("STARTING_GOLD", "50"),
        "GodotProject/Scripts/Inventory.gd": ("MAX_STACK", "99"),
    }
    readme = (DELIVERY_ROOT / "README.md").read_text(encoding="utf-8")
    for rel, (constant, value) in expected.items():
        source = (DELIVERY_ROOT / rel).read_text(encoding="utf-8")
        assert re.search(rf"const\s+{constant}\s*:?=\s*{re.escape(value)}\b", source), (
            f"{rel} missing const {constant} = {value}"
        )
        assert constant in readme, f"README parameter table missing {constant}"
        assert value in readme

    project_text = (DELIVERY_ROOT / "GodotProject" / "project.godot").read_text(encoding="utf-8")
    assert 'run/main_scene="res://Scenes/Main.tscn"' in project_text
    assert "SAMPLE_INTERVAL_SECONDS" in readme and "回滚值" in readme


def test_verify_delivery_cli_reports_seven_checks_with_fake_godot(fake_godot: Path):
    command = [
        sys.executable,
        "scripts/verify_delivery.py",
        "--root",
        "starrail-farm",
        "--godot",
        str(fake_godot),
    ]
    completed = subprocess.run(
        command, cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=60
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    lines = completed.stdout.splitlines()
    assert lines[0] == "DELIVERY_OK checks=7 passed=7 failed=0"
    assert sum(1 for line in lines if line.startswith("[PASS] ")) == 7
    assert not any(line.startswith("[FAIL]") for line in lines)

    json_run = subprocess.run(
        command + ["--json"], cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=60
    )
    assert json_run.returncode == 0
    payload = json.loads(json_run.stdout)
    assert payload["ok"] is True
    assert payload["checks"] == 7
    assert payload["passed"] == 7
    assert payload["failed"] == 0
    assert [item["name"] for item in payload["results"]] == [
        "structure",
        "project_config",
        "trajectories",
        "reviews",
        "license",
        "supply_quantity",
        "runtime",
    ]
