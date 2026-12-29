"""订单 22718：Harbor 题包 `b6_ml_framework_bugfix_13705` 的验收测试（对应验收标准 1-4）。"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
PKG = REPO_ROOT / "b6_ml_framework_bugfix_13705"
RUN_PY = PKG / "rubric" / "run.py"


def _run_grader(candidate: Path) -> dict:
    proc = subprocess.run(
        [sys.executable, str(RUN_PY), "--candidate", str(candidate)],
        cwd=str(PKG),
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return json.loads(proc.stdout)


@pytest.fixture(scope="module")
def reference_grade() -> dict:
    return _run_grader(PKG / "reference_solution" / "src")


@pytest.fixture(scope="module")
def empty_grade() -> dict:
    return _run_grader(PKG / "environment" / "src")


def test_acceptance_1_complete_task_package(reference_grade: dict, empty_grade: dict):
    """验收标准 1：任务、环境、参考解、Rubric、Blocking Criteria 齐全且可运行。"""
    required = [
        "TASK.md",
        "SOURCES.md",
        "LICENSE.md",
        "pytest.ini",
        "environment/Dockerfile",
        "environment/requirements.txt",
        "environment/init.sh",
        "environment/src/__init__.py",
        "environment/src/tensor.py",
        "environment/src/autograd.py",
        "environment/src/optimizer.py",
        "reference_solution/src/__init__.py",
        "reference_solution/src/tensor.py",
        "reference_solution/src/autograd.py",
        "reference_solution/src/optimizer.py",
        "rubric/rubric.yaml",
        "rubric/blocking_criteria.yaml",
        "rubric/run.py",
        "test/conftest.py",
        "test/test_autograd.py",
        "test/test_optimizer.py",
        "test/test_coverage.py",
    ]
    missing = [rel for rel in required if not (PKG / rel).is_file()]
    assert missing == []

    task_text = (PKG / "TASK.md").read_text(encoding="utf-8")
    for token in (
        "matmul_backward",
        "relu_backward",
        "lr_schedule",
        "SGD.step",
        "environment/init.sh",
        "rubric/run.py",
    ):
        assert token in task_text

    env = dict(os.environ)
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env.get("PATH", "")
    init_proc = subprocess.run(
        ["bash", "environment/init.sh"],
        cwd=str(PKG),
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert init_proc.returncode == 0, init_proc.stdout + init_proc.stderr
    assert "TensorGraph starter import OK" in init_proc.stdout

    # 参考解实测全绿：100 分、四维各 25、覆盖率 >= 85%、ruff 零告警
    assert reference_grade["total_score"] == 100
    assert reference_grade["blocking"] == []
    assert reference_grade["dimension_scores"] == {
        "code_quality": 25,
        "test_quality": 25,
        "change_scope": 25,
        "code_style": 25,
    }
    assert reference_grade["metrics"]["failures"] == 0
    assert reference_grade["metrics"]["errors"] == 0
    assert reference_grade["metrics"]["percent_covered"] >= 85.0
    assert reference_grade["metrics"]["ruff"]["violations"] == 0

    # 初始含 Bug 源码（等价空提交）必须被阻挡为 0 分
    assert empty_grade["total_score"] == 0
    assert empty_grade["metrics"]["failures"] > 0
    assert "BLK-02" in {b["id"] for b in empty_grade["blocking"]}
    assert "BLK-05" in {b["id"] for b in empty_grade["blocking"]}


def test_acceptance_2_rubric_four_dimensions_deterministic(
    reference_grade: dict, empty_grade: dict, tmp_path: Path
):
    """验收标准 2：Rubric 覆盖四维、20 条可执行细则、空提交得 0 分、判分确定。"""
    rubric_text = (PKG / "rubric" / "rubric.yaml").read_text(encoding="utf-8")
    rubric = yaml.safe_load(rubric_text)
    dims = {dim["id"]: dim for dim in rubric["dimensions"]}
    assert set(dims) == {"code_quality", "test_quality", "change_scope", "code_style"}
    assert len(rubric["dimensions"]) == 4
    total_items = 0
    for dim in rubric["dimensions"]:
        assert dim["weight"] == 25
        assert sum(item["weight"] for item in dim["items"]) == 25
        for item in dim["items"]:
            total_items += 1
            assert item["check"].strip()
            assert item["threshold"].strip()
            assert item["weight"] == 5
    assert total_items == 20
    assert rubric["scale"] == 100
    for subjective in ("酌情", "主观", "适当给分"):
        assert subjective not in rubric_text

    blocking = yaml.safe_load(
        (PKG / "rubric" / "blocking_criteria.yaml").read_text(encoding="utf-8")
    )
    blocking_ids = {item["id"] for item in blocking["blocking_criteria"]}
    assert {"BLK-01", "BLK-02", "BLK-03", "BLK-04", "BLK-05"} <= blocking_ids

    # 空提交 0 分；参考解 100 分
    assert empty_grade["total_score"] == 0
    assert empty_grade["raw_score"] > 0  # 展示 blocking 归零而非全项失败
    assert reference_grade["total_score"] == 100

    # 判分确定性：重复判分结果逐项一致
    again = _run_grader(PKG / "reference_solution" / "src")
    assert again["total_score"] == reference_grade["total_score"]
    assert [(i["id"], i["passed"], i["score"]) for i in again["items"]] == [
        (i["id"], i["passed"], i["score"]) for i in reference_grade["items"]
    ]

    # 部分修复（只修 autograd.py）→ 测试仍失败 → BLK-02 归零
    partial = tmp_path / "partial"
    shutil.copytree(PKG / "environment" / "src", partial)
    shutil.copy2(PKG / "reference_solution" / "src" / "autograd.py", partial / "autograd.py")
    partial_grade = _run_grader(partial)
    assert partial_grade["total_score"] == 0
    assert "BLK-02" in {b["id"] for b in partial_grade["blocking"]}

    # 触碰非修复文件（tensor.py）→ BLK-04 归零
    scope_bad = tmp_path / "scope_bad"
    shutil.copytree(PKG / "reference_solution" / "src", scope_bad)
    with (scope_bad / "tensor.py").open("a", encoding="utf-8") as handle:
        handle.write("\n# scope violation\n")
    scope_grade = _run_grader(scope_bad)
    assert scope_grade["total_score"] == 0
    assert "BLK-04" in {b["id"] for b in scope_grade["blocking"]}


def test_acceptance_3_model_attempts_present_and_scored():
    """验收标准 3：附至少一个主流强模型试做结果（输入提示、完整输出代码、Rubric 判分）。"""
    reports = sorted((PKG / "model_attempts").glob("*_report.md"))
    assert len(reports) >= 1
    for report in reports:
        slug = report.name[: -len("_report.md")]
        text = report.read_text(encoding="utf-8")
        for section in (
            "## 1. 输入提示",
            "## 2. 模型输出代码",
            "## 3. Rubric 判分",
            "## 4. 失败项分析",
        ):
            assert section in text

        candidate_dir = PKG / "model_attempts" / "candidates" / slug
        assert candidate_dir.is_dir()
        for filename in ("autograd.py", "optimizer.py"):
            pattern = rf"### `src/{re.escape(filename)}`\n\n```python\n(.*?)\n```"
            match = re.search(pattern, text, re.S)
            assert match, f"{report.name} 缺少 {filename} 的完整代码块"
            candidate_code = (candidate_dir / filename).read_text(encoding="utf-8").rstrip("\n")
            assert match.group(1) == candidate_code

        raw_response = PKG / "model_attempts" / "raw" / f"{slug}_response.json"
        assert raw_response.is_file()
        payload = json.loads(raw_response.read_text(encoding="utf-8"))
        assert any(
            block.get("type") == "text" and block.get("text")
            for block in payload.get("content", [])
        )
        prompt_file = PKG / "model_attempts" / "raw" / f"{slug}_prompt.txt"
        assert prompt_file.is_file()
        assert "matmul_backward" in prompt_file.read_text(encoding="utf-8")

        grade = _run_grader(candidate_dir)
        stored_grade = json.loads(
            (PKG / "model_attempts" / f"{slug}_grade.json").read_text(encoding="utf-8")
        )
        assert grade["total_score"] == stored_grade["total_score"]
        assert grade["dimension_scores"] == stored_grade["dimension_scores"]
        assert f"总分：**{grade['total_score']} / 100**" in text
        assert grade["total_score"] > 0
        assert grade["metrics"]["failures"] == 0


def test_acceptance_4_sources_and_license_cover_all_files():
    """验收标准 4：来源与授权说明逐文件覆盖，MIT 许可覆盖训练/评测/改写加工。"""
    sources_text = (PKG / "SOURCES.md").read_text(encoding="utf-8")
    license_text = (PKG / "LICENSE.md").read_text(encoding="utf-8")
    for token in ("MIT", "训练", "评测", "改写"):
        assert token in sources_text
        assert token in license_text
    assert "无真实生产数据" in sources_text
    assert "Permission is hereby granted" in license_text

    files = []
    for path in sorted(PKG.rglob("*")):
        if not path.is_file():
            continue
        if "__pycache__" in path.parts or ".pytest_cache" in path.parts:
            continue
        if path.suffix == ".pyc":
            continue
        files.append(path.relative_to(PKG).as_posix())
    assert len(files) >= 35
    missing = [rel for rel in files if rel not in sources_text]
    assert missing == []


def test_delivery_readme_and_order_doc():
    """交付要求：docs/orders/22718.md 存在（技术栈/快速开始/验收标准对应），根 README 有索引行。"""
    doc = REPO_ROOT / "docs" / "orders" / "22718.md"
    assert doc.is_file()
    doc_text = doc.read_text(encoding="utf-8")
    for heading in ("技术栈", "快速开始", "验收标准逐条对应"):
        assert heading in doc_text
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert "docs/orders/22718.md" in readme
    assert "| **#22718** |" in readme
