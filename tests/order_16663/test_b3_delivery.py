"""订单 16663：B3 可运行游戏工程（多人联机）交付测试。

四条验收标准逐条对应：
  1. 多人联机·可运行游戏工程材料 + 结构/格式说明
  2. 工程能运行 / 轨迹三要素可对齐 / 评审可定位到版本场景
  3. 写明可供量
  4. 来源与授权说明
"""
from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
DELIVERABLE = REPO_ROOT / "b3_multiplayer_game_07651"


def _load_verify_module():
    path = DELIVERABLE / "scripts" / "verify_delivery.py"
    spec = importlib.util.spec_from_file_location("verify_delivery_16663", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


vd = _load_verify_module()


def _find_godot() -> str | None:
    candidates = [
        os.environ.get("GODOT_BIN"),
        "/usr/local/bin/godot",
        str(REPO_ROOT / ".godot43" / "godot"),
        shutil.which("godot"),
        shutil.which("godot4"),
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file() and os.access(candidate, os.X_OK):
            return candidate
    return None


# --- 验收标准 1：材料 + 结构/格式说明 -------------------------------------


def test_deliverable_tree_and_format_doc():
    ok, detail = vd.check_tree_paths(DELIVERABLE)
    assert ok, detail

    task = (DELIVERABLE / "TASK.md").read_text(encoding="utf-8")
    for token in (
        "交付结构与格式说明",
        "启动命令与联机步骤",
        "端口",
        "7000",
        "godot --headless --path game",
        "--mock-server",
        "DISCLOSURE.md",
        "SOURCES.md",
        "LICENSE.md",
        "TRAJECTORY.md",
        "REVIEW_1.md",
    ):
        assert token in task, f"TASK.md missing {token!r}"

    project = (DELIVERABLE / "game/project.godot").read_text(encoding="utf-8")
    assert 'run/main_scene="res://main.tscn"' in project
    assert '"4.3"' in project

    scene = (DELIVERABLE / "game/main.tscn").read_text(encoding="utf-8")
    assert 'res://scripts/server.gd' in scene

    for script in (
        "config.gd",
        "server.gd",
        "player.gd",
        "matchmaker.gd",
        "ball.gd",
        "network_sync.gd",
    ):
        text = (DELIVERABLE / "game/scripts" / script).read_text(encoding="utf-8")
        assert text.lstrip().startswith("extends "), f"{script} is not a GDScript class"
        assert len(text) > 200, f"{script} unexpectedly short"


def test_game_project_contract_and_no_hardcoded_config():
    ok, detail = vd.check_project_structure(DELIVERABLE)
    assert ok, detail

    config = (DELIVERABLE / "game/scripts/config.gd").read_text(encoding="utf-8")
    for token in (
        "DEFAULT_PORT := 7000",
        "DEFAULT_MAX_PLAYERS := 4",
        "DEFAULT_SYNC_HZ := 15",
        "DEFAULT_SYNC_MAX_ERROR_SECONDS := 0.1",
        "DEFAULT_CONNECT_TIMEOUT_SECONDS := 15.0",
        'OS.get_environment',
        '_env_int("B3_PORT", DEFAULT_PORT)',
        "B3_MAX_PLAYERS",
        "B3_SYNC_HZ",
        "B3_SYNC_MAX_ERROR_SECONDS",
    ):
        assert token in config, f"config.gd missing {token!r}"

    for script in ("server.gd", "player.gd", "matchmaker.gd", "ball.gd", "network_sync.gd"):
        code = vd.strip_gd_comments(
            (DELIVERABLE / "game/scripts" / script).read_text(encoding="utf-8")
        )
        assert "GameConfig." in code, f"{script} must use GameConfig"
        assert "OS.get_environment" not in code, f"{script} reads env directly"
        assert "B3_" not in code, f"{script} hardcodes env var names"


# --- 验收标准 2：工程能运行 / 轨迹三要素对齐 / 评审定位版本场景 ------------


def test_godot_headless_mock_server_exits_zero():
    godot = _find_godot()
    if godot is None:
        pytest.skip("Godot 4.3 binary not available; set GODOT_BIN to run this test")
    status, detail = vd.check_godot_runtime(DELIVERABLE, godot)
    assert status == "PASS", detail
    assert "mock_server_ok" in detail


def test_trajectory_three_rounds_aligned_within_half_second():
    ok, detail, scenes, max_diff = vd.parse_trajectory(DELIVERABLE)
    assert ok, detail
    assert max_diff <= 0.5, detail
    assert len(scenes) == 3
    assert "双人抢球" in scenes
    assert "边角反弹" in scenes
    assert "满房拒绝" in scenes

    text = (DELIVERABLE / "TRAJECTORY.md").read_text(encoding="utf-8")
    headers = [line for line in text.splitlines() if line.startswith("## Round")]
    assert len(headers) == 3
    for header in headers:
        assert "版本 v1.0" in header, header

    shots = list((DELIVERABLE / "game/assets/screenshots").glob("*.png"))
    assert len(shots) == 9
    for shot in shots:
        assert shot.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n", shot.name


def test_restore_game_git_bundle_has_ten_commits(tmp_path):
    dest = tmp_path / "game-clone"
    proc = subprocess.run(
        [
            sys.executable,
            str(DELIVERABLE / "scripts/restore_game_git.py"),
            "--dest",
            str(dest),
        ],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    describe = subprocess.run(
        ["git", "-C", str(dest), "describe", "--tags"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    assert describe == "v1.0"
    count = subprocess.run(
        ["git", "-C", str(dest), "rev-list", "--count", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    assert count == "10"
    tags = subprocess.run(
        ["git", "-C", str(dest), "tag", "--list"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    assert tags == ["v0.1", "v0.2", "v0.3", "v0.4", "v0.5", "v0.6", "v0.7", "v0.8", "v0.9", "v1.0"]


def test_bundle_tree_matches_game_and_reviews_locate_version_scene():
    ok_bundle, detail_bundle, describe = vd.check_bundle(DELIVERABLE)
    assert ok_bundle, detail_bundle
    assert describe == "v1.0"

    ok_traj, detail_traj, scenes, _ = vd.parse_trajectory(DELIVERABLE)
    assert ok_traj, detail_traj

    ok_reviews, detail_reviews = vd.check_reviews(DELIVERABLE, describe, scenes)
    assert ok_reviews, detail_reviews

    for name in ("REVIEW_1.md", "REVIEW_2.md"):
        text = (DELIVERABLE / name).read_text(encoding="utf-8")
        assert "- 版本: v1.0" in text
        assert "- 场景: " in text
        assert "复现" in text


# --- 验收标准 3：可供量 -----------------------------------------------------


def test_disclosure_counts_match_actual_files():
    ok_bundle, detail_bundle, _ = vd.check_bundle(DELIVERABLE)
    assert ok_bundle, detail_bundle
    bundle_count = "10" if "commits=10" in detail_bundle else None
    trajectory_text = (DELIVERABLE / "TRAJECTORY.md").read_text(encoding="utf-8")
    ok, detail = vd.check_disclosure(DELIVERABLE, bundle_count, trajectory_text)
    assert ok, detail
    assert detail == "工程=1 版本提交=10 轨迹=3 评审=2 草案=2"


# --- 验收标准 4：来源与授权 -------------------------------------------------


def test_sources_cover_every_deliverable_file():
    ok, detail = vd.check_sources(DELIVERABLE)
    assert ok, detail
    assert detail.startswith("37 deliverable files")
    text = (DELIVERABLE / "SOURCES.md").read_text(encoding="utf-8")
    assert "自建" in text and "虚构" in text
    for rel in (
        "game_history.bundle",
        "game/scripts/server.gd",
        "game/assets/screenshots/r1_001.png",
        "REVIEW_1.md",
        "TRAJECTORY.md",
    ):
        assert f"`{rel}`" in text, f"SOURCES.md missing {rel}"


def test_license_covers_ai_training_and_derivative_works():
    ok, detail = vd.check_license(DELIVERABLE)
    assert ok, detail
    text = (DELIVERABLE / "LICENSE.md").read_text(encoding="utf-8")
    for token in ("MIT License", "CC BY 4.0", "AI", "训练", "评测", "改写", "凭证", "隐私"):
        assert token in text, f"LICENSE.md missing {token!r}"


def test_no_credentials_pii_or_real_data():
    ok, detail = vd.check_privacy(DELIVERABLE)
    assert ok, detail


# --- 整体交付自检（8 项核心检查） -------------------------------------------


def test_verify_delivery_cli_reports_eight_passed():
    godot = _find_godot() or "/usr/local/bin/godot"
    proc = subprocess.run(
        [
            sys.executable,
            "scripts/verify_delivery.py",
            "--root",
            "./b3_multiplayer_game_07651",
            "--godot",
            godot,
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert proc.stdout.strip().splitlines()[-1] == "8 passed"
    assert proc.stdout.count("[PASS]") >= 8
    assert "[FAIL]" not in proc.stdout
    if _find_godot():
        assert "[PASS] godot_runtime:" in proc.stdout
        assert "mock_server_ok" in proc.stdout
