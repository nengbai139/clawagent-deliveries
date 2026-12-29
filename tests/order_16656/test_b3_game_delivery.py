"""Acceptance tests for order 16656: B3 runnable game project delivery.

Each acceptance criterion is covered by at least one test below; the mapping is
also written into docs/orders/16656.md and the delivery body.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
DELIVERY_ROOT = REPO_ROOT / "b3_game_07644"
SCRIPT_PATH = REPO_ROOT / "scripts" / "validate_delivery.py"


def _load_validator():
    spec = importlib.util.spec_from_file_location("validate_delivery_16656", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


vd = _load_validator()


# --- Acceptance criterion 1: deliverable set + structure/format spec -------

def test_manifest_declares_deliverables_and_structure():
    detail = vd.check_file_completeness(DELIVERY_ROOT)
    assert "files" in detail
    manifest = (DELIVERY_ROOT / "MANIFEST.md").read_text(encoding="utf-8")
    # structure & format specification sections
    for heading in ("交付结构与格式说明", "格式约定", "可运行步骤与命令"):
        assert heading in manifest, f"MANIFEST missing {heading}"
    # the required deliverables of the proposal exist on disk
    for rel in (
        "MANIFEST.md",
        "design_draft.md",
        "version_history.md",
        "SOURCES.md",
        "game_project/Assets/Scripts/GameLoop.cs",
        "game_project/Assets/Scripts/WaveSpawner.cs",
        "game_project/Assets/Scripts/TowerAI.cs",
        "game_project/Assets/Scripts/UIManager.cs",
        "game_project/Assets/Scripts/SaveLoad.cs",
        "game_project/Assets/Scripts/InputRecorder.cs",
        "game_project/Assets/Scripts/ReplayValidator.cs",
        "play_traces/trace_01/input_log.csv",
        "play_traces/trace_02/input_log.csv",
        "play_traces/trace_03/input_log.csv",
        "play_reviews/reviewer_a.md",
        "play_reviews/reviewer_b.md",
    ):
        assert (DELIVERY_ROOT / rel).is_file(), f"missing deliverable {rel}"


def test_design_draft_defines_three_levels_and_failure_condition():
    vd.check_structure_consistency(DELIVERY_ROOT, "2022.3")
    draft = (DELIVERY_ROOT / "design_draft.md").read_text(encoding="utf-8")
    levels = [
        json.loads(p.read_text(encoding="utf-8"))
        for p in sorted((DELIVERY_ROOT / "game_project/Assets/Resources/Levels").glob("*.json"))
    ]
    assert len(levels) == 3
    for lv in levels:
        assert lv["scene"] in draft
        assert lv["level_id"] in draft
        assert lv["difficulty"] == "困难"
        assert len(lv["waves"]) > 0
    assert "BaseHp <= 0" in draft
    assert "边界取上界" in draft


# --- Acceptance criterion 2: runnable project / trace alignment / review ---

def test_unity_project_is_runnable_with_complete_scripts_and_scenes():
    detail = vd.check_structure_consistency(DELIVERY_ROOT, "2022.3")
    assert "Unity 2022.3" in detail
    version_txt = (DELIVERY_ROOT / "game_project/ProjectSettings/ProjectVersion.txt").read_text(encoding="utf-8")
    assert "m_EditorVersion: 2022.3." in version_txt
    # all three scenes exist and are wired in build settings
    scenes = sorted((DELIVERY_ROOT / "game_project/Assets/Scenes").glob("*.unity"))
    assert len(scenes) == 3
    build_settings = (DELIVERY_ROOT / "game_project/ProjectSettings/EditorBuildSettings.asset").read_text(encoding="utf-8")
    for scene in scenes:
        assert f"Assets/Scenes/{scene.name}" in build_settings
    # game loop contains the fixed timestep + win/lose boundaries
    loop_src = (DELIVERY_ROOT / "game_project/Assets/Scripts/GameLoop.cs").read_text(encoding="utf-8")
    assert "BaseHp <= 0" in loop_src
    assert "pathProgress >= 1.0f" in loop_src
    assert "Config.fixed_timestep" in loop_src


def test_gameplay_tunables_live_only_in_json_config():
    config = json.loads(
        (DELIVERY_ROOT / "game_project/Assets/Resources/Config/game_config.json").read_text(encoding="utf-8")
    )
    assert config["fixed_timestep"] == 0.02
    assert config["trace_alignment_tolerance_frames"] == 1
    assert len(config["towers"]) == 4
    # C# sources must load config from Resources and must not embed tower numbers
    cs_dir = DELIVERY_ROOT / "game_project/Assets/Scripts"
    combined = "\n".join(p.read_text(encoding="utf-8") for p in sorted(cs_dir.glob("*.cs")))
    assert "GameConfigLoader.Load()" in combined
    assert 'Resources.Load<TextAsset>("Levels/' in combined or 'LevelsResourceRoot' in combined
    for token in ("60", "90", "120", "80", "12.0", "46.0", "3.5", "5.5", "2.75"):
        # no standalone numeric literal equal to a JSON tunable
        import re
        assert not re.search(r"(?<![0-9.])" + re.escape(token) + r"(?![0-9.])", combined), token


def test_play_traces_align_screen_input_result_within_one_frame():
    detail = vd.check_trace_alignment(DELIVERY_ROOT)
    assert "3 traces" in detail
    assert "max_error=" in detail
    for trace_id in ("trace_01", "trace_02", "trace_03"):
        td = DELIVERY_ROOT / "play_traces" / trace_id
        summary = json.loads((td / "summary.json").read_text(encoding="utf-8"))
        rec = summary["recording"]
        assert rec["alignment_tolerance_frames"] == 1
        assert rec["measured_max_error_frames"] <= 1.0
        # three elements present: screen frames, input csv, result entries
        assert summary["frames"]
        assert summary["results"]
        assert (td / "input_log.csv").is_file()
        assert summary["elements"]["screen"] == "frames/"
        assert summary["elements"]["input"] == "input_log.csv"
        # first line of csv uses the documented column order
        header = (td / "input_log.csv").read_text(encoding="utf-8").splitlines()[0]
        assert header == "timestamp_ms,frame,input_event,scene,version"
        # csv, summary and version history agree on scene/version
        assert summary["scene"] in {"scene_01_tutorial", "scene_02_refinery", "scene_03_citadel"}
        assert summary["version"] == "v1.0.0"


def test_play_reviews_locate_version_and_scene():
    detail = vd.check_review_locating(DELIVERY_ROOT)
    assert "2 reviews" in detail
    for name, expected_scene, expected_trace in (
        ("reviewer_a.md", "scene_02_refinery", "trace_02"),
        ("reviewer_b.md", "scene_03_citadel", "trace_03"),
    ):
        text = (DELIVERY_ROOT / "play_reviews" / name).read_text(encoding="utf-8")
        assert f"- Version: v1.0.0" in text
        assert f"- Scene: {expected_scene}" in text
        assert expected_trace in text
        assert "复现结果: 失败 0 / 5（错误率 0.0）" in text


# --- Acceptance criterion 3: available supply quantity --------------------

def test_manifest_declares_available_supply_quantity():
    detail = vd.check_supply_quantity(DELIVERY_ROOT)
    assert "available=3 sets" in detail
    assert "per-delivery=1 set" in detail
    manifest = (DELIVERY_ROOT / "MANIFEST.md").read_text(encoding="utf-8")
    assert "可供量：同类可运行游戏工程 **3 套**" in manifest
    assert "每次交付 **1 套**" in manifest
    assert "交付单位" in manifest


# --- Acceptance criterion 4: sources & license ----------------------------

def test_sources_cover_every_file_and_allow_training():
    detail = vd.check_sources_license(DELIVERY_ROOT)
    assert "licenses=CC0-1.0/MIT" in detail
    sources = (DELIVERY_ROOT / "SOURCES.md").read_text(encoding="utf-8")
    assert "允许用于 AI 模型训练与评测" in sources
    assert "允许改写加工" in sources
    # human-inspectable origin rows for representative artefacts
    for needle in (
        "`game_project/Assets/Scripts/GameLoop.cs`",
        "`game_project/Assets/Art/tower_pulse.png`",
        "`play_traces/trace_01/frames/frame_0000.png`",
        "`play_reviews/reviewer_a.md`",
    ):
        assert needle in sources


# --- End-to-end CLI verification ------------------------------------------

def test_validate_delivery_cli_reports_seven_passed():
    proc = subprocess.run(
        [sys.executable, "scripts/validate_delivery.py", "--root", "b3_game_07644", "--unity", "2022.3"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert proc.stdout.strip().splitlines()[-1] == "7 passed"
    assert proc.stdout.count("PASS") == 7


def test_validator_rejects_tampered_trace_alignment(tmp_path):
    """Negative control: a corrupted frame timestamp must fail check 3."""
    import shutil

    copy_root = tmp_path / "b3_game_07644"
    shutil.copytree(DELIVERY_ROOT, copy_root)
    summary_path = copy_root / "play_traces" / "trace_01" / "summary.json"
    data = json.loads(summary_path.read_text(encoding="utf-8"))
    data["frames"][1]["timestamp_ms"] += 500
    summary_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    with pytest.raises(vd.ValidationError) as exc_info:
        vd.check_trace_alignment(copy_root)
    assert any("时间戳" in e for e in exc_info.value.errors)
