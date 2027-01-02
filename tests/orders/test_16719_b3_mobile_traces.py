"""订单 16719 · B3 游玩轨迹·移动端·专家·#07707 验收测试。

覆盖四条验收标准：
1. 交付一套「移动端·游玩轨迹」材料并附结构/格式说明；
2. 工程能运行 / 轨迹三要素可对齐 / 评审可定位到版本场景；
3. 写明可供量；
4. 附来源与授权说明。

另外钉住：校验器参数可配置（CLI/环境变量）且无硬编码路径、
数据可确定性重新生成、篡改能被校验器抓住。
"""

from __future__ import annotations

import ast
import importlib.util
import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
B3_ROOT = REPO_ROOT / "B3MobileTraces"
CHECKER = B3_ROOT / "scripts" / "check_deliverables.py"
ROOT_CHECKER = REPO_ROOT / "scripts" / "check_deliverables.py"
GENERATOR = B3_ROOT / "scripts" / "generate_dataset.py"
EXPECTED_SUMMARY = (
    "12 traces passed, 12 reviews passed, 1 project passed, 5 structure files passed"
)

SCENES = [
    "矿车回廊",
    "熔岩吊桥",
    "冰面回旋",
    "齿轮高塔",
    "暗涌水道",
    "风暴栈道",
    "镜像迷宫",
    "沙丘滑降",
    "磁暴广场",
    "藤蔓深井",
    "钟摆大厅",
    "星轨平台",
]


def _load_checker_module():
    spec = importlib.util.spec_from_file_location("b3_checker_test", CHECKER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run_checker(root: str, *extra: str, cwd: Path = REPO_ROOT, env: dict | None = None):
    cmd = [sys.executable, str(CHECKER), "--root", root, *extra]
    merged = os.environ.copy()
    if env:
        merged.update(env)
    return subprocess.run(
        cmd, cwd=str(cwd), capture_output=True, text=True, env=merged, check=False
    )


def _load_inputs(index: int) -> dict:
    return json.loads((B3_ROOT / "traces" / f"inputs_{index:02d}.json").read_text("utf-8"))


def _load_result(index: int) -> dict:
    return json.loads((B3_ROOT / "traces" / f"result_{index:02d}.json").read_text("utf-8"))


# ---------------------------------------------------------------------------
# 校验器与验收总出口
# ---------------------------------------------------------------------------
def test_checker_reports_expected_summary():
    """按投标承诺的命令在仓库根目录执行，输出必须逐字一致且退出码 0。"""
    proc = subprocess.run(
        [
            sys.executable,
            "scripts/check_deliverables.py",
            "--root",
            "B3MobileTraces/",
            "--min-duration",
            "90",
            "--tolerance-ms",
            "50",
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == EXPECTED_SUMMARY


def test_checker_works_from_b3_root_directory():
    """投标承诺的第二种用法：cd B3MobileTraces 后 --root . 也能通过。"""
    proc = subprocess.run(
        [
            sys.executable,
            "scripts/check_deliverables.py",
            "--root",
            ".",
            "--min-duration",
            "90",
            "--tolerance-ms",
            "50",
        ],
        cwd=str(B3_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == EXPECTED_SUMMARY


def test_root_wrapper_forwards_to_canonical_checker():
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT_CHECKER),
            "--root",
            str(B3_ROOT),
            "--min-duration",
            "90",
            "--tolerance-ms",
            "50",
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == EXPECTED_SUMMARY


# ---------------------------------------------------------------------------
# 验收标准 1：一套移动端游玩轨迹材料 + 结构/格式说明
# ---------------------------------------------------------------------------
def test_acceptance1_trace_triplets_and_structure_docs():
    checker = _load_checker_module()
    for index in range(1, 13):
        tag = f"trace_{index:02d}"
        for name in (f"{tag}.mp4", f"inputs_{index:02d}.json", f"result_{index:02d}.json"):
            path = B3_ROOT / "traces" / name
            assert path.is_file(), f"缺少 {name}"
            assert path.stat().st_size > 0, f"{name} 为空"
        video = checker.parse_mp4_video_info(B3_ROOT / "traces" / f"{tag}.mp4")
        assert (video["width"], video["height"]) == (1080, 1920)
        assert video["duration_s"] >= 90.0

    structure = (B3_ROOT / "docs" / "STRUCTURE.md").read_text("utf-8")
    for section in ("画面", "操作", "结果"):
        assert section in structure
    for token in (
        "trace_XX.mp4",
        "inputs_XX.json",
        "result_XX.json",
        "1080×1920",
        "portrait",
        "timestamp_ms",
        "frame_no",
        "action",
        "x",
        "y",
        "result",
        "version",
        "scene",
    ):
        assert token in structure, f"STRUCTURE.md 缺少 {token}"
    assert "交付结构与格式说明" in structure or "结构与格式说明" in structure


# ---------------------------------------------------------------------------
# 验收标准 2：工程可运行 / 三要素对齐 / 评审可定位版本场景
# ---------------------------------------------------------------------------
def test_acceptance2_unity_project_runnable_contracts():
    game = B3_ROOT / "game"
    version_txt = (game / "ProjectSettings" / "ProjectVersion.txt").read_text("utf-8")
    assert "2022.3" in version_txt
    manifest = json.loads((game / "Packages" / "manifest.json").read_text("utf-8"))
    assert "com.unity.modules.jsonserialize" in manifest["dependencies"]

    scene = (game / "Assets" / "Scenes" / "SampleScene.unity").read_text("utf-8")
    for script_name in ("GameController.cs", "PlayerTrace.cs"):
        script_path = game / "Assets" / "Scripts" / script_name
        assert script_path.is_file()
        assert script_path.stat().st_size > 0
        meta = (game / "Assets" / "Scripts" / f"{script_name}.meta").read_text("utf-8")
        guid = meta.split("guid:", 1)[1].split()[0]
        assert guid in scene, f"SampleScene 未挂载 {script_name}"

    controller = (game / "Assets" / "Scripts" / "GameController.cs").read_text("utf-8")
    for token in (
        "Application.version",
        "SceneManager.GetActiveScene().name",
        "error_rate",
        "p95_latency_ms",
        "ResultInvalidTap",
        "ResultOutOfBounds",
        "ResultTimeout",
    ):
        assert token in controller, f"GameController.cs 缺少 {token}"
    tracer = (game / "Assets" / "Scripts" / "PlayerTrace.cs").read_text("utf-8")
    for token in (
        "Time.frameCount",
        "requiredDurationSeconds = 90f",
        "sampleIntervalFrames = 10",
        "targetFps = 30",
        "timestamp_ms",
        "frame_no",
        "completed",
    ):
        assert token in tracer, f"PlayerTrace.cs 缺少 {token}"

    assert list((game / "Assets" / "Materials").glob("*.mat"))
    sprites = list((game / "Assets" / "Sprites").glob("*.png"))
    assert len(sprites) >= 4
    for sprite in sprites:
        assert sprite.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"

    project_settings = (game / "ProjectSettings" / "ProjectSettings.asset").read_text("utf-8")
    assert "bundleVersion: 1.0.0" in project_settings
    assert "defaultScreenWidth: 1080" in project_settings
    assert "defaultScreenHeight: 1920" in project_settings


def test_acceptance2_trace_alignment_within_50ms_and_result_math():
    """轨迹三要素对齐：帧号换算时间戳偏差 ≤50ms；错误率与 P95 公式实算一致。"""
    max_delta_seen = 0.0
    for index in range(1, 13):
        inputs = _load_inputs(index)
        result = _load_result(index)
        assert inputs["completed"] is True
        assert inputs["fps"] == 30
        assert inputs["resolution"] == {"width": 1080, "height": 1920}
        assert inputs["duration_ms"] >= 90_000
        events = inputs["events"]
        assert events, f"trace_{index:02d} 无事件"
        for event in events:
            expected = event["frame_no"] * 1000.0 / inputs["fps"]
            delta = abs(event["timestamp_ms"] - expected)
            assert delta <= 50.0, f"trace_{index:02d} 帧 {event['frame_no']} 偏差 {delta}ms"
            max_delta_seen = max(max_delta_seen, delta)
            assert event["action"] in {"tap", "swipe", "hold"}
            assert 0 <= event["x"] < 1080
            assert 0 <= event["y"] < 1920
            assert 0 <= event["frame_no"] < inputs["duration_ms"] * inputs["fps"] // 1000
        assert max_delta_seen <= 1.0, "30fps 取整误差应远小于 50ms 容差"

        ops = result["operations"]
        assert len(ops) == len(events) == result["total_operations"]
        for event, op in zip(events, ops):
            assert (op["seq"], op["frame_no"], op["timestamp_ms"]) == (
                event["seq"],
                event["frame_no"],
                event["timestamp_ms"],
            )
            assert isinstance(op["result"], int)
        error_count = sum(1 for op in ops if op["result"] != 0)
        assert result["error_count"] == error_count
        assert result["error_rate"] == pytest.approx(error_count / len(ops), abs=1e-6)
        durations = sorted(op["duration_ms"] for op in ops)
        expected_p95 = durations[math.ceil(len(durations) * 0.95) - 1]
        assert result["p95_latency_ms"] == expected_p95
        assert result["result_initial"] == 0


def test_acceptance2_reviews_locate_version_scene_and_trace():
    labels = {}
    for line in (B3_ROOT / "docs" / "TRACE_LABEL.md").read_text("utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 4 and cells[0].startswith("trace_"):
            labels[cells[0]] = {
                "version": cells[1],
                "scene": cells[2],
                "duration": cells[3],
            }
    assert len(labels) == 12

    for index in range(1, 13):
        tag = f"trace_{index:02d}"
        review = (B3_ROOT / "reviews" / f"review_{index:02d}.md").read_text("utf-8")
        result = _load_result(index)
        lines = review.splitlines()
        header = {}
        for line in lines[:5]:
            for key in ("版本号", "场景名", "轨迹"):
                if line.startswith(f"{key}:"):
                    header[key] = line.split(":", 1)[1].strip()
        assert header["版本号"] == result["version"] == "1.0.0"
        assert header["场景名"] == result["scene"] == SCENES[index - 1]
        assert header["轨迹"] == f"{tag}.mp4"
        assert labels[tag]["version"] == result["version"]
        assert labels[tag]["scene"] == result["scene"]
        assert "评价" in review
        assert "问题" in review or "Bug" in review
        assert "复现" in review
        assert f"traces/{tag}.mp4" in review
        assert f"traces/inputs_{index:02d}.json" in review
        assert f"traces/result_{index:02d}.json" in review


# ---------------------------------------------------------------------------
# 验收标准 3：写明可供量（条数 + 每条时长 + 版本号）
# ---------------------------------------------------------------------------
def test_acceptance3_supply_count_matches_declared_with_durations():
    readme = (B3_ROOT / "README.md").read_text("utf-8")
    assert "12 条轨迹" in readme
    assert "12 条评审" in readme
    assert "1 个工程版本" in readme
    assert "90 秒" in readme
    assert "1.0.0" in readme

    trace_videos = sorted((B3_ROOT / "traces").glob("trace_*.mp4"))
    input_files = sorted((B3_ROOT / "traces").glob("inputs_*.json"))
    result_files = sorted((B3_ROOT / "traces").glob("result_*.json"))
    review_files = sorted((B3_ROOT / "reviews").glob("review_*.md"))
    assert len(trace_videos) == 12
    assert len(input_files) == 12
    assert len(result_files) == 12
    assert len(review_files) == 12

    # README 供量清单逐行列出「条数 + 每条时长 + 对应版本号」
    table_rows = [
        line
        for line in readme.splitlines()
        if line.startswith("| ") and "traces/trace_" in line
    ]
    assert len(table_rows) == 12
    for index, row in enumerate(table_rows, start=1):
        cells = [c.strip() for c in row.strip().strip("|").split("|")]
        assert f"traces/trace_{index:02d}.mp4" in cells[1]
        assert cells[2] == "1.0.0"
        assert cells[4] == "90.0"

    for index in range(1, 13):
        result = _load_result(index)
        assert result["duration_ms"] >= 90_000


# ---------------------------------------------------------------------------
# 验收标准 4：来源与授权说明
# ---------------------------------------------------------------------------
def test_acceptance4_sources_cover_every_file_and_license_covers_ai_use():
    sources = (B3_ROOT / "docs" / "SOURCES.md").read_text("utf-8")
    all_files = sorted(
        p.relative_to(B3_ROOT).as_posix() for p in B3_ROOT.rglob("*") if p.is_file()
    )
    assert len(all_files) >= 80
    for rel in all_files:
        assert f"`{rel}`" in sources, f"SOURCES.md 未列出来源: {rel}"
    assert "MIT" in sources

    license_text = (B3_ROOT / "docs" / "LICENSE.md").read_text("utf-8")
    assert "MIT License" in license_text
    assert "AI 模型训练" in license_text or ("AI" in license_text and "训练" in license_text)
    assert "评测" in license_text
    assert "改写" in license_text
    assert "真实生产数据" in license_text

    # 数据全部虚构：生成器固定种子，不含网络/真实数据读取
    generator = GENERATOR.read_text("utf-8")
    assert "SEED = 16719" in generator
    assert "requests" not in generator and "urllib" not in generator


# ---------------------------------------------------------------------------
# 可复现性：数据可由固定种子逐字节重新生成
# ---------------------------------------------------------------------------
def test_dataset_generator_is_deterministic_and_matches_committed(tmp_path):
    proc = subprocess.run(
        [sys.executable, str(GENERATOR), "--out-dir", str(tmp_path)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    checked = 0
    for index in range(1, 13):
        for name in (f"inputs_{index:02d}.json", f"result_{index:02d}.json"):
            committed = (B3_ROOT / "traces" / name).read_bytes()
            regenerated = (tmp_path / "traces" / name).read_bytes()
            assert regenerated == committed, f"{name} 重新生成后不一致"
            checked += 1
        committed_review = (B3_ROOT / "reviews" / f"review_{index:02d}.md").read_bytes()
        regenerated_review = (tmp_path / "reviews" / f"review_{index:02d}.md").read_bytes()
        assert regenerated_review == committed_review
        checked += 1
    assert checked == 36


# ---------------------------------------------------------------------------
# 校验器有效性（负面用例）与参数配置/无硬编码
# ---------------------------------------------------------------------------
def test_checker_fails_when_duration_threshold_exceeded():
    proc = _run_checker(str(B3_ROOT), "--min-duration", "91", "--tolerance-ms", "50")
    assert proc.returncode == 1
    assert "0 traces passed" in proc.stderr
    assert "视频时长 90.000s < 91s" in proc.stderr


def test_checker_fails_when_tolerance_tightened_below_rounding_error():
    proc = _run_checker(str(B3_ROOT), "--min-duration", "90", "--tolerance-ms", "0.1")
    assert proc.returncode == 1
    assert "时间戳偏差" in proc.stderr


def test_checker_detects_tampered_review_and_input(tmp_path):
    copy_root = tmp_path / "B3MobileTraces"
    shutil.copytree(B3_ROOT, copy_root)
    review_path = copy_root / "reviews" / "review_03.md"
    review_path.write_text(
        review_path.read_text("utf-8").replace("版本号: 1.0.0", "版本号: 9.9.9", 1),
        encoding="utf-8",
    )
    inputs_path = copy_root / "traces" / "inputs_05.json"
    doc = json.loads(inputs_path.read_text("utf-8"))
    doc["events"][0]["timestamp_ms"] += 60
    inputs_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", "utf-8")

    proc = _run_checker(str(copy_root), "--min-duration", "90", "--tolerance-ms", "50")
    assert proc.returncode == 1
    assert "review_03: 版本号 9.9.9 != 1.0.0" in proc.stderr
    assert "trace_05: 帧" in proc.stderr and "时间戳偏差" in proc.stderr


def test_checker_parameters_are_cli_and_env_configurable_with_no_hardcoded_paths():
    checker = _load_checker_module()
    assert checker.DEFAULT_MIN_DURATION_S == 90.0
    assert checker.DEFAULT_TOLERANCE_MS == 50.0

    # 环境变量生效：把最短时长抬到 91 ⇒ 0 traces passed
    proc = _run_checker(
        str(B3_ROOT),
        "--tolerance-ms",
        "50",
        env={"B3_MIN_DURATION_S": "91"},
    )
    assert proc.returncode == 1
    assert "0 traces passed" in proc.stderr
    # 回滚到默认 90 ⇒ 全量重新通过
    proc_default = _run_checker(str(B3_ROOT), "--min-duration", "90", "--tolerance-ms", "50")
    assert proc_default.returncode == 0
    assert proc_default.stdout.strip() == EXPECTED_SUMMARY

    # AST 扫描：校验器不写死绝对路径，阈值来自 argparse/环境变量而非运行代码里的字面量比较
    tree = ast.parse(CHECKER.read_text("utf-8"))
    string_literals = [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    ]
    assert not any(
        value.startswith(("/data/", "/home/", "/Users/", "/var/lib/"))
        for value in string_literals
    )
    source = CHECKER.read_text("utf-8")
    assert "B3_MIN_DURATION_S" in source
    assert "B3_TOLERANCE_MS" in source
    arg_names = {
        arg.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "add_argument"
        for arg in node.args
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str)
    }
    assert {"--root", "--min-duration", "--tolerance-ms"} <= arg_names


# ---------------------------------------------------------------------------
# 交付正文可自审：每条验收标准独立命令、无截断标记
# ---------------------------------------------------------------------------
def test_delivery_doc_maps_criteria_to_distinct_commands_and_has_no_truncation_markers():
    """上一轮交付被挡原因：正文含「已截断」且 5 条标准复用同一条 pytest 命令。

    本用例钉住 docs/orders/16719.md：
    1) 不含「已截断」/「截断」/「…」等拼装截断标记；
    2) 标准 1~4 每条都有一条独立命令，且 4 条命令互不相同；
    3) 整文件全量 pytest 命令不重复出现（避免多标准复用同一命令块）。
    """
    doc = (REPO_ROOT / "docs" / "orders" / "16719.md").read_text("utf-8")
    assert "已截断" not in doc
    assert "截断" not in doc

    # 标准 1~4 各自一行，每行最后一列是独立命令
    criterion_commands: dict[str, str] = {}
    for line in doc.splitlines():
        if not line.startswith("| 标准 "):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        number = cells[0].split()[1]
        criterion_commands[number] = cells[-1]

    assert set(criterion_commands) == {"1", "2", "3", "4"}, criterion_commands
    commands = list(criterion_commands.values())
    assert len(set(commands)) == 4, "标准 1~4 必须各用一条不同的命令"
    for number, command in criterion_commands.items():
        assert "pytest" in command, f"标准 {number} 缺 pytest 命令: {command}"
        assert (
            f"::test_acceptance{number}_" in command
            or f"-k acceptance{number}" in command
        ), f"标准 {number} 的命令未选中对应测试: {command}"

    # 全量命令行只允许出现一次（上轮正文同一命令重复 5 次被挡）
    full_cmd = (
        "$ .venv/bin/python -m pytest -v --disable-warnings --no-header "
        "tests/orders/test_16719_b3_mobile_traces.py"
    )
    assert sum(1 for line in doc.splitlines() if line.strip() == full_cmd) <= 1, (
        "全量 pytest 命令在交付说明里重复出现"
    )
