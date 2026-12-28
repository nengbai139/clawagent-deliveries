"""订单 16693 · cozy_stacker 休闲小品·游玩轨迹 交付测试。

覆盖四条验收标准：
1. 交付一套「休闲小品·游玩轨迹」材料并附结构/格式说明
2. 工程能运行 / 轨迹三要素可对齐 / 评审可定位到版本场景
3. 写明可供量
4. 附来源与授权说明
"""

from __future__ import annotations

import ast
import csv
import fnmatch
import hashlib
import json
import math
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEMO = REPO_ROOT / "cozy_stacker_demo"
TRAJ = DEMO / "trajectory"
CSV_PATH = TRAJ / "cozy_stacker_trajectory.csv"
FRAMES_DIR = TRAJ / "frames"
ENGINE_LOG = TRAJ / "engine.log"
VERIFY_PY = TRAJ / "verify.py"
HEADLESS_PY = DEMO / "project" / "cozy_stacker" / "Sim" / "headless_game.py"

EXPECTED_COLUMNS = ["frame_ms", "level_id", "scene", "action", "result"]
LEVEL_IDS = ["Level_01", "Level_02", "Level_03"]
SCENE_BY_LEVEL = {
    "Level_01": "Level_01_StackRoom",
    "Level_02": "Level_02_TowerYard",
    "Level_03": "Level_03_MoonShelf",
}
ALLOWED_ACTIONS = {"move_left", "move_right", "drop", "wait"}
ALLOWED_RESULTS = {"success", "fail", "pending"}
LEVEL_FRAMES = {"Level_01": 360, "Level_02": 270, "Level_03": 270}


def _read_csv() -> tuple[list[str], list[list[str]]]:
    with CSV_PATH.open(newline="", encoding="utf-8") as fh:
        reader = csv.reader(fh)
        header = next(reader)
        rows = [row for row in reader if row]
    return header, rows


def _parse_engine_log() -> tuple[dict[str, str], dict[int, dict[str, str]]]:
    header: dict[str, str] = {}
    entries: dict[int, dict[str, str]] = {}
    for line in ENGINE_LOG.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("#"):
            for part in line.lstrip("# ").split():
                if "=" in part:
                    key, value = part.split("=", 1)
                    header[key] = value
            continue
        fields = dict(part.split("=", 1) for part in line.split() if "=" in part)
        entries[int(fields["row"])] = fields
    return header, entries


def _png_size(path: Path) -> tuple[int, int]:
    head = path.read_bytes()[:24]
    assert head[:8] == b"\x89PNG\r\n\x1a\n", f"{path.name} 不是合法 PNG"
    return struct.unpack(">II", head[16:24])


def _run_verify(csv_path: Path, frames_dir: Path, engine_log: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [
            sys.executable,
            str(VERIFY_PY),
            "--csv",
            str(csv_path),
            "--frames",
            str(frames_dir),
            "--engine-log",
            str(engine_log),
        ],
        cwd=str(DEMO),
        capture_output=True,
        text=True,
    )


def _parse_verify_stdout(stdout: str) -> dict[str, str]:
    parsed: dict[str, str] = {}
    for line in stdout.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            parsed[key.strip()] = value.strip()
    return parsed


def _matches_source_pattern(relative_path: str, pattern: str) -> bool:
    if pattern.endswith("/**"):
        prefix = pattern[:-3]
        return relative_path == prefix or relative_path.startswith(prefix + "/")
    return fnmatch.fnmatch(relative_path, pattern)


# ---------------------------------------------------------------------------
# 验收标准 1：材料齐全 + 结构/格式说明
# ---------------------------------------------------------------------------


def test_delivery_structure_and_format_spec():
    assert (DEMO / "STRUCTURE.md").is_file()
    assert (DEMO / "SOURCES.md").is_file()
    assert (DEMO / "LICENSE").is_file()
    assert (DEMO / "project" / "cozy_stacker" / "Assets" / "Scripts" / "GameManager.cs").is_file()
    assert (DEMO / "project" / "cozy_stacker" / "Assets" / "Scripts" / "TrajectoryRecorder.cs").is_file()
    assert (DEMO / "project" / "cozy_stacker" / "Assets" / "Scripts" / "LevelDefinition.cs").is_file()
    assert CSV_PATH.is_file()
    assert FRAMES_DIR.is_dir()
    assert ENGINE_LOG.is_file()
    assert VERIFY_PY.is_file()
    assert (DEMO / "review" / "playtest_scorecard.md").is_file()

    structure = (DEMO / "STRUCTURE.md").read_text(encoding="utf-8")
    for token in ("可运行工程", "游玩轨迹", "试玩评审", "frame_ms,level_id,scene,action,result", "可供量"):
        assert token in structure, f"STRUCTURE.md 缺少 {token!r}"
    for col in EXPECTED_COLUMNS:
        assert f"`{col}`" in structure, f"STRUCTURE.md 缺少列定义 {col}"
    assert "480×270" in structure
    assert "L<level>_F<row>" in structure
    assert "30fps" in structure

    header, rows = _read_csv()
    assert header == EXPECTED_COLUMNS
    assert len(rows) == 900


def test_csv_values_follow_documented_schema():
    header, rows = _read_csv()
    assert header == EXPECTED_COLUMNS
    assert len(rows) == 900

    counts = {level: 0 for level in LEVEL_IDS}
    actions_seen: set[str] = set()
    results_seen: set[str] = set()
    previous_level = None

    for idx, raw in enumerate(rows):
        assert len(raw) == 5, f"row={idx + 1} 列数不是 5"
        frame_ms, level_id, scene, action, result = raw
        expected_ms = (idx * 1000 + 15) // 30
        assert int(frame_ms) == expected_ms, f"row={idx + 1} frame_ms={frame_ms} 期望 {expected_ms}"
        assert level_id in LEVEL_IDS
        assert scene == SCENE_BY_LEVEL[level_id]
        assert action in ALLOWED_ACTIONS
        assert result in ALLOWED_RESULTS
        counts[level_id] += 1
        actions_seen.add(action)
        results_seen.add(result)
        if previous_level is not None:
            assert LEVEL_IDS.index(level_id) >= LEVEL_IDS.index(previous_level), "关卡顺序回退"
        previous_level = level_id

    assert counts == LEVEL_FRAMES
    assert actions_seen == ALLOWED_ACTIONS
    assert results_seen == ALLOWED_RESULTS


# ---------------------------------------------------------------------------
# 验收标准 2：工程能运行 / 轨迹三要素可对齐 / 评审可定位版本场景
# ---------------------------------------------------------------------------


def test_unity_project_runnable_and_level_rules():
    project = DEMO / "project" / "cozy_stacker"
    version_txt = (project / "ProjectSettings" / "ProjectVersion.txt").read_text(encoding="utf-8")
    assert "m_EditorVersion: 2022.3" in version_txt

    manifest = json.loads((project / "Packages" / "manifest.json").read_text(encoding="utf-8"))
    deps = manifest["dependencies"]
    assert "com.unity.inputsystem" in deps
    assert "com.unity.ugui" in deps

    level_def = (project / "Assets" / "Scripts" / "LevelDefinition.cs").read_text(encoding="utf-8")
    for level_id in LEVEL_IDS:
        assert f'"{level_id}"' in level_def
        assert f'"{SCENE_BY_LEVEL[level_id]}"' in level_def
    assert 'Version = "0.1.2"' in level_def
    assert "NormalizeLevelId" in level_def
    assert "TotalDeliveredFrames = 900" in level_def
    assert "TotalAvailableFrames = 1350" in level_def
    assert "FramesPerRound = 90" in level_def

    game_manager = (project / "Assets" / "Scripts" / "GameManager.cs").read_text(encoding="utf-8")
    assert "LoadLevel" in game_manager
    assert "NormalizeLevelId" in game_manager
    assert "TrajectoryRecorder" in game_manager
    assert "OnActionChanged" in game_manager
    assert '"drop"' in game_manager
    assert '"pending"' in game_manager
    assert "SceneManager.LoadScene" in game_manager

    recorder = (project / "Assets" / "Scripts" / "TrajectoryRecorder.cs").read_text(encoding="utf-8")
    assert 'CsvHeader = "frame_ms,level_id,scene,action,result"' in recorder
    assert "MaxFrames" in recorder
    assert "overflow" in recorder
    assert "OverflowMarker = \"pending\"" in recorder
    assert "Fps = 30" in recorder or "Fps = LevelDefinition.Fps" in recorder

    builder = (project / "Assets" / "Editor" / "CozyStackerSceneBuilder.cs").read_text(encoding="utf-8")
    assert '[MenuItem("CozyStacker/Build Level Scenes")]' in builder
    assert "LevelDefinition.Levels" in builder
    assert "SaveScene" in builder
    assert "EditorBuildSettings.scenes" in builder


def test_headless_runtime_regenerates_committed_artifacts(tmp_path):
    out_dir = tmp_path / "trajectory"
    proc = subprocess.run(
        [sys.executable, str(HEADLESS_PY), "--out-dir", str(out_dir)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert "generated rows=900 frames=900 version=0.1.2" in proc.stdout

    assert (out_dir / "cozy_stacker_trajectory.csv").read_bytes() == CSV_PATH.read_bytes()
    assert (out_dir / "engine.log").read_bytes() == ENGINE_LOG.read_bytes()

    committed_frames = sorted(p.name for p in FRAMES_DIR.iterdir() if p.is_file())
    regenerated_frames = sorted(p.name for p in (out_dir / "frames").iterdir() if p.is_file())
    assert regenerated_frames == committed_frames
    assert len(regenerated_frames) == 900
    for name in committed_frames:
        assert (out_dir / "frames" / name).read_bytes() == (FRAMES_DIR / name).read_bytes(), name

    # 生成结果可追溯到同一版本
    assert "version=0.1.2" in (out_dir / "engine.log").read_text(encoding="utf-8").splitlines()[0]


def test_verify_script_passes_with_zero_mismatch():
    proc = _run_verify(CSV_PATH, FRAMES_DIR, ENGINE_LOG)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    fields = _parse_verify_stdout(proc.stdout)
    assert fields["rows"] == "900"
    assert fields["frames"] == "900"
    assert fields["mismatch"] == "0"
    assert float(fields["P95_error"]) <= 1.0
    assert fields["RESULT"] == "PASS"
    assert "7 checks passed" in proc.stdout


def test_verify_rejects_missing_screenshot(tmp_path):
    frames_copy = tmp_path / "frames"
    frames_copy.mkdir()
    missing = "L02_F0381.png"
    for frame in FRAMES_DIR.iterdir():
        if frame.is_file() and frame.name != missing:
            os.symlink(frame, frames_copy / frame.name)

    proc = _run_verify(CSV_PATH, frames_copy, ENGINE_LOG)
    assert proc.returncode == 1
    fields = _parse_verify_stdout(proc.stdout)
    assert fields["RESULT"] == "FAIL"
    assert int(fields["mismatch"]) >= 1
    assert missing in proc.stdout


def test_verify_rejects_bad_csv_header(tmp_path):
    lines = CSV_PATH.read_text(encoding="utf-8").splitlines()
    lines[0] = "frame_ms,level_id,scene,action"  # 少了 result 列
    bad_csv = tmp_path / "bad_header.csv"
    bad_csv.write_text("\n".join(lines) + "\n", encoding="utf-8")

    proc = _run_verify(bad_csv, FRAMES_DIR, ENGINE_LOG)
    assert proc.returncode == 1
    fields = _parse_verify_stdout(proc.stdout)
    assert fields["RESULT"] == "FAIL"
    assert "csv_header" in proc.stdout


def test_trajectory_three_elements_align_to_version_and_scene():
    header, rows = _read_csv()
    assert header == EXPECTED_COLUMNS
    assert len(rows) == 900

    log_header, log_entries = _parse_engine_log()
    assert log_header.get("engine") == "cozy_stacker"
    assert log_header.get("version") == "0.1.2"
    assert log_header.get("fps") == "30"
    assert len(log_entries) == 900

    frame_files = {p.name: p for p in FRAMES_DIR.iterdir() if p.is_file()}
    assert len(frame_files) == 900
    errors: list[float] = []
    fingerprinted: set[str] = set()

    for idx, raw in enumerate(rows):
        row_no = idx + 1
        frame_ms_s, level_id, scene, action, result = raw
        frame_no = int(level_id.split("_")[-1])
        frame_name = f"L{frame_no:02d}_F{row_no:04d}.png"
        assert frame_name in frame_files, f"row={row_no} 缺截图 {frame_name}"

        # 画面：尺寸 480x270，内容有指纹（非空文件）
        assert _png_size(frame_files[frame_name]) == (480, 270)
        digest = hashlib.sha256(frame_files[frame_name].read_bytes()).hexdigest()
        fingerprinted.add(digest)

        # 时间/场景/操作/结果：与 engine.log 同版本同场景逐行对齐
        entry = log_entries[row_no]
        assert entry["frame_ms"] == frame_ms_s
        assert entry["level_id"] == level_id
        assert entry["scene"] == scene
        engine_ms = int(entry["engine_frame_ms"])
        assert level_id in LEVEL_IDS
        assert action in ALLOWED_ACTIONS
        assert result in ALLOWED_RESULTS
        errors.append(abs(engine_ms - int(frame_ms_s)) * 30.0 / 1000.0)

    assert len(fingerprinted) == 900, "900 帧截图内容应逐帧不同"
    sorted_errors = sorted(errors)
    p95 = sorted_errors[max(0, math.ceil(0.95 * len(sorted_errors)) - 1)]
    assert p95 <= 1.0

    # 画面、操作、结果三要素按同一行号/时间段对齐
    level2 = [row for row in rows if row[1] == "Level_02"]
    assert len(level2) == 270
    assert rows[380] == ["12667", "Level_02", "Level_02_TowerYard", "drop", "success"]


def test_review_scorecard_locates_version_and_scene():
    scorecard = (DEMO / "review" / "playtest_scorecard.md").read_text(encoding="utf-8")

    for level_id in LEVEL_IDS:
        assert f"`{level_id}`" in scorecard
        assert f"`{SCENE_BY_LEVEL[level_id]}`" in scorecard
    assert scorecard.count("| 0.1.2 |") >= 3, "3 个场景评分都应带版本号 0.1.2"

    assert "BUG-07681-01" in scorecard
    assert "发现版本：`0.1.0`" in scorecard
    assert "修复版本：`0.1.1`" in scorecard
    assert "验证版本：`0.1.2`" in scorecard
    assert "level_id：`Level_02`" in scorecard
    assert "scene：`Level_02_TowerYard`" in scorecard
    assert "L02_F0381.png" in scorecard
    assert "frame_ms=12667" in scorecard

    _, rows = _read_csv()
    assert rows[380] == ["12667", "Level_02", "Level_02_TowerYard", "drop", "success"]
    assert (FRAMES_DIR / "L02_F0381.png").is_file()


# ---------------------------------------------------------------------------
# 验收标准 3：写明可供量
# ---------------------------------------------------------------------------


def test_available_volume_declared_and_matches_csv():
    structure = (DEMO / "STRUCTURE.md").read_text(encoding="utf-8")
    assert "可供量" in structure
    assert "1350 帧 = 90 帧/局 × 5 局/级 × 3 级" in structure
    assert "900 帧 = 90 帧/局 × 10 局" in structure
    assert "`Level_01` 4 局（360 帧）" in structure
    assert "`Level_02` 3 局（270 帧）" in structure
    assert "`Level_03` 3 局（270 帧）" in structure
    assert "余量：450 帧" in structure

    # 算术一致：90*5*3=1350；交付 90*10=900；余量 450
    assert 90 * 5 * 3 == 1350
    assert 90 * 10 == 900
    assert 1350 - 900 == 450
    assert 4 * 90 + 3 * 90 + 3 * 90 == 900

    # 声明与 CSV 实际行数/关卡分布一致
    _, rows = _read_csv()
    assert len(rows) == 900
    counts = {level: sum(1 for row in rows if row[1] == level) for level in LEVEL_IDS}
    assert counts == {"Level_01": 360, "Level_02": 270, "Level_03": 270}


# ---------------------------------------------------------------------------
# 验收标准 4：来源与授权说明
# ---------------------------------------------------------------------------


def test_sources_and_license_cover_all_deliverables():
    license_text = (DEMO / "LICENSE").read_text(encoding="utf-8")
    assert license_text.startswith("MIT License")
    assert "Permission is hereby granted" in license_text

    sources = (DEMO / "SOURCES.md").read_text(encoding="utf-8")
    assert "MIT" in sources
    assert "AI 模型训练" in sources
    assert "改写" in sources

    patterns: list[str] = []
    for line in sources.splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 2 or cells[0] in ("路径模式",) or set(cells[0]) <= set("-: "):
            continue
        patterns.extend(re.findall(r"`([^`]+)`", cells[0]))
    assert patterns, "SOURCES.md 未解析到路径模式"

    all_files = sorted(
        path.relative_to(DEMO).as_posix()
        for path in DEMO.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts and ".pytest_cache" not in path.parts
    )
    assert len(all_files) > 900, "应覆盖 900 张截图及代码文档"
    uncovered = [
        rel
        for rel in all_files
        if not any(_matches_source_pattern(rel, pattern) for pattern in patterns)
    ]
    assert not uncovered, f"SOURCES.md 未覆盖以下文件: {uncovered[:10]}"

    # 每个列出的模式都真实命中至少一个文件（避免写空泛声明）
    for pattern in patterns:
        assert any(_matches_source_pattern(rel, pattern) for rel in all_files), pattern


def test_sources_compliance_and_traceability_declared():
    sources = (DEMO / "SOURCES.md").read_text(encoding="utf-8")
    for token in (
        "虚构测试数据",
        "不含真实生产数据",
        "有效凭证",
        "个人隐私",
        "无第三方",
        "headless_game.py",
        "全部文件",
        "0.1.2",
    ):
        assert token in sources, f"SOURCES.md 缺少合规/可追溯声明 {token!r}"

    # 工程、轨迹、评审三类交付物都有来源与许可证记录
    for path_token in (
        "project/cozy_stacker/**",
        "trajectory/cozy_stacker_trajectory.csv",
        "trajectory/frames/*.png",
        "review/playtest_scorecard.md",
    ):
        assert f"`{path_token}`" in sources


# ---------------------------------------------------------------------------
# 配置集中声明（AST 扫描：关键参数只在模块顶层定义一次，函数内不重复硬编码）
# ---------------------------------------------------------------------------


def _ast_top_level_assignments(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    values: dict[str, object] = {}
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if isinstance(target, ast.Name):
                try:
                    values[target.id] = ast.literal_eval(node.value)
                except (ValueError, SyntaxError):
                    values[target.id] = "<expr>"
            elif isinstance(target, (ast.Tuple, ast.List)) and isinstance(node.value, (ast.Tuple, ast.List)):
                for name_node, value_node in zip(target.elts, node.value.elts):
                    if isinstance(name_node, ast.Name):
                        try:
                            values[name_node.id] = ast.literal_eval(value_node)
                        except (ValueError, SyntaxError):
                            values[name_node.id] = "<expr>"
    return tree, values


def _function_reassigned_names(tree: ast.AST) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for inner in ast.walk(node):
                if isinstance(inner, ast.Assign):
                    for target in inner.targets:
                        if isinstance(target, ast.Name):
                            names.add(target.id)
    return names


def test_config_values_centrally_declared_ast_scan():
    headless_tree, headless_values = _ast_top_level_assignments(HEADLESS_PY)
    assert headless_values["VERSION"] == "0.1.2"
    assert headless_values["FPS"] == 30
    assert headless_values["FRAMES_PER_ROUND"] == 90
    assert headless_values["BEAT_FRAMES"] == 30
    assert (headless_values["WIDTH"], headless_values["HEIGHT"]) == (480, 270)
    assert headless_values["TOTAL_DELIVERED_FRAMES"] == "<expr>"
    assert headless_values["TOTAL_AVAILABLE_FRAMES"] == "<expr>"

    core_names = {
        "VERSION",
        "FPS",
        "WIDTH",
        "HEIGHT",
        "FRAMES_PER_ROUND",
        "BEAT_FRAMES",
        "LEVELS",
        "TOTAL_DELIVERED_FRAMES",
        "TOTAL_AVAILABLE_FRAMES",
    }
    assert not (_function_reassigned_names(headless_tree) & core_names)

    verify_tree, verify_values = _ast_top_level_assignments(VERIFY_PY)
    assert verify_values["FPS"] == 30
    assert verify_values["EXPECTED_ROWS"] == 900
    assert verify_values["MAX_P95_ERROR_FRAMES"] == 1.0
    assert (verify_values["FRAME_WIDTH"], verify_values["FRAME_HEIGHT"]) == (480, 270)
    verify_core = {"FPS", "EXPECTED_ROWS", "MAX_P95_ERROR_FRAMES", "FRAME_WIDTH", "FRAME_HEIGHT"}
    assert not (_function_reassigned_names(verify_tree) & verify_core)

    level_def = (DEMO / "project" / "cozy_stacker" / "Assets" / "Scripts" / "LevelDefinition.cs").read_text(
        encoding="utf-8"
    )
    assert re.search(r'Version\s*=\s*"0\.1\.2"', level_def)
    assert re.search(r"Fps\s*=\s*30\b", level_def)
    assert re.search(r"FramesPerRound\s*=\s*90\b", level_def)
    assert re.search(r"TotalDeliveredFrames\s*=\s*900\b", level_def)
    assert re.search(r"TotalAvailableFrames\s*=\s*1350\b", level_def)

