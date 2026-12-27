"""订单 16651「遗迹守卫者」交付物测试。

覆盖四条验收标准：
1. 结构/格式说明齐全；
2. 工程可运行（静态 + Unity 探测契约）、轨迹三要素对齐、评审可定位到版本场景；
3. 可供量写明；
4. 来源与授权逐文件覆盖且允许训练/改写。

另含负例测试，证明校验器真的能抓出缺文件、坏轨迹、缺版本、未授权文件、拒绝训练等缺陷。
"""

from __future__ import annotations

import ast
import csv
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
VALIDATOR_PATH = REPO_ROOT / "scripts" / "validate_deliverables.py"
RELIC_ROOT = REPO_ROOT / "relic-guardian"


def _load_validator():
    spec = importlib.util.spec_from_file_location("validate_deliverables_16651", VALIDATOR_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def validator():
    return _load_validator()


@pytest.fixture(scope="module")
def cfg(validator):
    return validator.load_config(RELIC_ROOT, None)


@pytest.fixture()
def root_copy(tmp_path):
    target = tmp_path / "relic-guardian"
    shutil.copytree(RELIC_ROOT, target)
    return target


@pytest.fixture()
def copy_cfg(validator, root_copy):
    return validator.load_config(root_copy, None)


# --------------------------------------------------------------- 验收标准 1
def test_std1_structure_and_format_documented(validator, cfg):
    result = validator.check_structure_and_format(RELIC_ROOT, cfg)
    assert result.ok, result.detail
    assert "required_paths=28/28" in result.detail
    assert "readme_markers=7/7" in result.detail

    readme = (RELIC_ROOT / "README.md").read_text(encoding="utf-8")
    for marker in ("目录结构与格式说明", "启动步骤", "格式说明", "场景索引", "可供量", "参数与配置", "验证"):
        assert marker in readme, f"README 缺少章节标记：{marker}"
    for required in (
        "README.md",
        "Design/draft.md",
        "History/CHANGELOG.md",
        "UnityProject/Assets/Scripts/PlayerController.cs",
        "UnityProject/Assets/Scripts/LevelManager.cs",
        "UnityProject/Assets/Scripts/TrajectoryRecorder.cs",
        "UnityProject/Assets/Scenes/Level1_5.unity",
        "UnityProject/Assets/Sprites",
        "UnityProject/Assets/Audio",
        "Trajectories/session_01.csv",
        "Trajectories/session_02.csv",
        "Trajectories/session_03.csv",
        "Reviews/review_log.md",
        "LICENSE.sources.md",
    ):
        assert (RELIC_ROOT / required).exists(), f"缺失交付路径：{required}"

    design = (RELIC_ROOT / "Design" / "draft.md").read_text(encoding="utf-8")
    for marker in ("玩法", "关卡", "范围边界"):
        assert marker in design

    history_result = validator.check_design_and_history(RELIC_ROOT, cfg)
    assert history_result.ok, history_result.detail
    assert len(history_result.metrics["versions"]) >= 6


# ------------------------------------------------------------ 验收标准 2a
def test_std2_unity_project_runnable_static(validator, cfg):
    result = validator.check_unity_project(RELIC_ROOT, cfg)
    assert result.ok, result.detail
    assert result.metrics["levels"] == 5
    assert result.metrics["scene_roots"] == 5

    scripts_dir = RELIC_ROOT / "UnityProject" / "Assets" / "Scripts"
    player = (scripts_dir / "PlayerController.cs").read_text(encoding="utf-8")
    assert 'Input.GetAxisRaw("Horizontal")' in player
    assert 'Input.GetButtonDown("Jump")' in player
    assert "BoxCastAll" in player
    assert "moveSpeed = 8" not in player and "jumpForce = 14" not in player

    level = (scripts_dir / "LevelManager.cs").read_text(encoding="utf-8")
    for token in ("LoadLevel", "RestartLevel", "HandleDeath", "HandleLevelCleared", "GameWon", "LevelState.Win", "ConsumeResultStatus"):
        assert token in level, f"LevelManager 缺少关键实现：{token}"

    recorder = (scripts_dir / "TrajectoryRecorder.cs").read_text(encoding="utf-8")
    assert "timestamp_ms,frame_no,input_key,result,version,scene" in recorder
    assert "OnApplicationQuit" in recorder
    assert "FlushAndClose" in recorder

    game_config = json.loads(
        (RELIC_ROOT / "UnityProject" / "Assets" / "Resources" / "game_config.json").read_text(encoding="utf-8")
    )
    assert game_config["player"]["moveSpeed"] == 8.0
    assert game_config["player"]["jumpForce"] == 14.0
    assert game_config["recording"]["trajectoryDir"] == "../../Trajectories"
    assert game_config["recording"]["flushEveryRows"] == 30
    assert game_config["recording"]["maxSessionFiles"] == 99
    assert [level_def["id"] for level_def in game_config["levels"]] == [
        "Level1", "Level2", "Level3", "Level4", "Level5",
    ]

    scene = (RELIC_ROOT / "UnityProject" / "Assets" / "Scenes" / "Level1_5.unity").read_text(encoding="utf-8")
    assert scene.startswith("%YAML 1.1")
    for name in ("Level1", "Level2", "Level3", "Level4", "Level5", "LevelManager", "TrajectoryRecorder"):
        assert f"m_Name: {name}" in scene

    for editor_script in ("ValidateProject.cs", "BuildScript.cs"):
        assert (RELIC_ROOT / "UnityProject" / "Assets" / "Editor" / editor_script).is_file()

    # Unity batchmode 探测命令契约（未安装 Unity 时不实际启动进程）
    command = validator.build_unity_batch_command(Path("/opt/Unity/Editor/Unity"), RELIC_ROOT / "UnityProject")
    assert command[0] == "/opt/Unity/Editor/Unity"
    for flag in ("-batchmode", "-nographics", "-quit", "-projectPath", "-executeMethod", "-logFile"):
        assert flag in command
    assert validator.UNITY_EXECUTE_METHOD in command
    assert command[command.index("-projectPath") + 1].endswith("UnityProject")

    missing_probe = validator.run_unity_probe(Path("/nonexistent/Unity"), RELIC_ROOT, cfg)
    assert not missing_probe.ok
    assert "editor not found" in missing_probe.detail


# ------------------------------------------------------------ 验收标准 2b
def test_std2_trajectory_three_elements_aligned(validator, cfg):
    result = validator.check_trajectory_alignment(RELIC_ROOT, cfg)
    assert result.ok, result.detail
    assert result.metrics["rows"] == 132
    assert result.metrics["aligned"] == 132
    assert result.metrics["alignment_rate"] == 1.0
    assert "alignment_rate=1.000" in result.detail

    allowed_inputs = set(cfg["trajectory"]["allowed_inputs"])
    allowed_results = set(cfg["trajectory"]["allowed_results"])
    scenes = set(cfg["unity"]["scene_names"])
    versions = set(validator.extract_versions(RELIC_ROOT, cfg))
    csv_files = sorted((RELIC_ROOT / "Trajectories").glob("*.csv"))
    assert len(csv_files) == 3
    for csv_file in csv_files:
        with csv_file.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        assert len(rows) >= 30
        prev_ts = prev_frame = -1
        for row in rows:
            assert row["timestamp_ms"] and row["frame_no"] and row["input_key"]
            ts = int(row["timestamp_ms"])
            frame = int(row["frame_no"])
            assert ts > prev_ts, f"{csv_file.name} timestamp 非严格递增"
            assert frame > prev_frame, f"{csv_file.name} frame_no 非严格递增"
            prev_ts, prev_frame = ts, frame
            assert row["input_key"] in allowed_inputs
            assert row["result"] in allowed_results
            assert row["version"] in versions
            assert row["scene"] in scenes
        assert any(row["result"] == "fail" for row in rows)
        assert any(row["result"] == "retry" for row in rows)
        assert any(row["result"] == "success" for row in rows)


# ------------------------------------------------------------ 验收标准 2c
def test_std2_reviews_locatable_to_version_and_scene(validator, cfg):
    result = validator.check_review_locator(RELIC_ROOT, cfg)
    assert result.ok, result.detail
    assert result.metrics["rows"] == 8
    assert result.metrics["scenes"] == 5

    text = (RELIC_ROOT / "Reviews" / "review_log.md").read_text(encoding="utf-8")
    table = validator.find_table(text, cfg["reviews"]["required_columns"])
    assert table is not None
    _, rows = table
    versions = set(validator.extract_versions(RELIC_ROOT, cfg))
    scenes = set(cfg["unity"]["scene_names"])
    seen_scenes = set()
    seen_versions = set()
    for row in rows:
        assert row["版本"] in versions
        assert row["场景"] in scenes
        assert row["评审者"] and row["问题描述"] and row["复现步骤"] and row["Bug 编号"]
        seen_scenes.add(row["场景"])
        seen_versions.add(row["版本"])
    assert seen_scenes == scenes
    assert len(seen_versions) >= 2


# --------------------------------------------------------------- 验收标准 3
def test_std3_supply_capacity_declared(validator, cfg):
    result = validator.check_supply_capacity(RELIC_ROOT, cfg)
    assert result.ok, result.detail
    assert "patterns=4/4" in result.detail
    readme = (RELIC_ROOT / "README.md").read_text(encoding="utf-8")
    assert "可供量" in readme
    for token in ("标品 1 套", "3 套", "1+3", "2 天"):
        assert token in readme
    assert (RELIC_ROOT / "README.md").exists()


# --------------------------------------------------------------- 验收标准 4
def test_std4_sources_and_licenses_cover_all_files(validator, cfg):
    result = validator.check_license_sources(RELIC_ROOT, cfg)
    assert result.ok, result.detail
    assert result.metrics["uncovered"] == []
    assert result.metrics["rows"] == result.metrics["files"]
    assert f"covered={result.metrics['files']}/{result.metrics['files']}" in result.detail

    text = (RELIC_ROOT / "LICENSE.sources.md").read_text(encoding="utf-8")
    table = validator.find_table(text, cfg["license"]["required_columns"])
    assert table is not None
    _, rows = table
    truthy = cfg["license"]["truthy_tokens"]
    for row in rows:
        assert row["来源"].strip()
        assert row["许可证"].strip()
        assert validator.is_truthy(row["允许训练"], truthy)
        assert validator.is_truthy(row["允许改写"], truthy)
    assert (RELIC_ROOT / "LICENSE").is_file()


# ------------------------------------------------------ 参数载体 / 无硬编码
def test_no_hardcoded_absolute_paths_or_shell_in_validator():
    source = VALIDATOR_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)
    forbidden_prefixes = ("/Users/", "/home/", "/data/", "/opt/", "/var/", "/tmp/", "C:\\", "D:\\")
    flagged: list[str] = []
    shell_true_lines: list[int] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if node.value.startswith(forbidden_prefixes):
                flagged.append(node.value)
        if isinstance(node, ast.keyword) and node.arg == "shell":
            if isinstance(node.value, ast.Constant) and node.value.value is True:
                shell_true_lines.append(node.value.lineno)
    assert flagged == [], f"校验器含绝对路径字面量：{flagged}"
    assert shell_true_lines == [], f"校验器禁止 shell=True：{shell_true_lines}"

    for key in ("min_rows", "min_sessions", "min_alignment_rate", "expected_player_defaults", "required_columns"):
        assert key in source  # 校验器通过 cfg 读取这些键，而不是内联阈值


def test_config_thresholds_are_not_hardcoded(validator, root_copy, copy_cfg):
    baseline = validator.check_trajectory_alignment(root_copy, copy_cfg)
    assert baseline.ok, baseline.detail

    config_path = root_copy / "config" / "validation.json"
    raised = json.loads(config_path.read_text(encoding="utf-8"))
    raised["trajectory"]["min_rows"] = 1000
    raised["unity"]["expected_player_defaults"]["moveSpeed"] = 999.0
    config_path.write_text(json.dumps(raised, ensure_ascii=False), encoding="utf-8")

    updated_cfg = validator.load_config(root_copy, None)
    trajectory_result = validator.check_trajectory_alignment(root_copy, updated_cfg)
    assert not trajectory_result.ok
    assert "min_rows" in trajectory_result.detail or "< 1000" in trajectory_result.detail

    unity_result = validator.check_unity_project(root_copy, updated_cfg)
    assert not unity_result.ok
    assert "moveSpeed" in unity_result.detail


# ------------------------------------------------------------------ 负例：校验器不是假绿
def test_validator_detects_broken_trajectory_row(validator, root_copy, copy_cfg):
    csv_path = root_copy / "Trajectories" / "session_01.csv"
    lines = csv_path.read_text(encoding="utf-8").splitlines()
    lines[5] = re.sub(r",(Idle|MoveRight|MoveLeft|Jump),", ",,", lines[5], count=1)
    csv_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = validator.check_trajectory_alignment(root_copy, copy_cfg)
    assert not result.ok
    assert result.metrics["alignment_rate"] < 1.0
    assert "invalid row" in result.detail


def test_validator_detects_missing_review_version(validator, root_copy, copy_cfg):
    review_path = root_copy / "Reviews" / "review_log.md"
    text = review_path.read_text(encoding="utf-8").replace("| BUG-001 | Player-A | v0.5.0 |", "| BUG-001 | Player-A | v9.9.9 |")
    review_path.write_text(text, encoding="utf-8")

    result = validator.check_review_locator(root_copy, copy_cfg)
    assert not result.ok
    assert "v9.9.9" in result.detail


def test_validator_detects_missing_structure_file(validator, root_copy, copy_cfg):
    (root_copy / "Design" / "draft.md").unlink()
    result = validator.check_structure_and_format(root_copy, copy_cfg)
    assert not result.ok
    assert "Design/draft.md" in result.detail


def test_validator_detects_unlicensed_file(validator, root_copy, copy_cfg):
    (root_copy / "UnityProject" / "Assets" / "Sprites" / "unlisted.png").write_bytes(b"not-in-license-table")
    result = validator.check_license_sources(root_copy, copy_cfg)
    assert not result.ok
    assert result.metrics["uncovered"] == ["UnityProject/Assets/Sprites/unlisted.png"]


def test_validator_detects_disallowed_license(validator, root_copy, copy_cfg):
    license_path = root_copy / "LICENSE.sources.md"
    lines = license_path.read_text(encoding="utf-8").splitlines()
    changed = False
    for index, line in enumerate(lines):
        if line.startswith("| UnityProject/Assets/Sprites/player.png |"):
            lines[index] = line.replace("| 是 | 是 |", "| 否 | 是 |", 1)
            changed = True
            break
    assert changed
    license_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = validator.check_license_sources(root_copy, copy_cfg)
    assert not result.ok
    assert "允许训练='否'" in result.detail


def test_validator_detects_wrong_player_default(validator, root_copy, copy_cfg):
    config_path = root_copy / "UnityProject" / "Assets" / "Resources" / "game_config.json"
    data = json.loads(config_path.read_text(encoding="utf-8"))
    data["player"]["jumpForce"] = 12.0
    config_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    result = validator.check_unity_project(root_copy, copy_cfg)
    assert not result.ok
    assert "jumpForce" in result.detail


# ------------------------------------------------------------------ CLI 真跑
def test_cli_exits_zero_and_prints_7_passed():
    completed = subprocess.run(
        [sys.executable, str(VALIDATOR_PATH), "--root", str(RELIC_ROOT)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert re.search(r"^7 passed in \d+\.\d{3}s$", completed.stdout.strip().splitlines()[-1])
    assert completed.stdout.count("PASS ") == 7
    assert "SKIP unity_runtime" in completed.stdout
