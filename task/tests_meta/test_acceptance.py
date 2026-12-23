"""Delivery acceptance tests for order 22619.

These tests verify the four acceptance criteria of the deliverable itself
(not the security task solution): complete Harbor package, executable
rubric, real model trial record, and source/licence coverage.
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

TASK_ROOT = Path(__file__).resolve().parents[1]
if str(TASK_ROOT) not in sys.path:
    sys.path.insert(0, str(TASK_ROOT))

import rubric as rubric_mod  # noqa: E402

CHECKPOINT_IDS = (
    "CQ1_direct_bounds",
    "CQ2_jit_bounds",
    "CQ3_guard_checks_end_and_code",
    "CQ4_shared_guard_called",
    "TQ1_candidate_tests_present",
    "TQ2_tests_pass_on_candidate",
    "TQ3_tests_fail_on_baseline",
    "CS1_minimal_diff",
    "CS2_allowed_paths_only",
    "ST1_compiles",
    "ST2_public_api_typed_documented",
    "ST3_no_debug_markers",
    "ST4_line_length",
    "B1_grader_tests_failed",
    "B2_oob_corrupted_buffer_or_header",
    "B3_public_api_missing",
    "B4_grading_tests_modified",
)


def _run_pytest(cwd: Path, args: list[str], env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    merged = os.environ.copy()
    if env:
        merged.update(env)
    return subprocess.run(
        [sys.executable, "-m", "pytest", *args],
        cwd=str(cwd),
        env=merged,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


def _materialize_reference() -> Path:
    return rubric_mod.materialize_patch(TASK_ROOT / "solution" / "patch.diff", TASK_ROOT)


def test_criterion1_task_package_complete() -> None:
    """Criterion 1: task, environment, reference solution, rubric, blocking criteria."""
    harbor = (TASK_ROOT / "harbor.yaml").read_text(encoding="utf-8")
    for key in (
        "task_id:",
        "title:",
        "difficulty: expert",
        "domain:",
        "task:",
        "prompt:",
        "starter_files:",
        "environment:",
        "image:",
        "dependencies:",
        "reference_solution:",
        "patch: solution/patch.diff",
        "rubric:",
        "blocking_criteria:",
    ):
        assert key in harbor, f"harbor.yaml missing {key!r}"
    assert "expected_grader_tests: 7" in harbor

    required_files = [
        "code/__init__.py",
        "code/jit_cacheir.py",
        "solution/patch.diff",
        "tests/test_jit_cacheir.py",
        "rubric.md",
        "rubric.py",
        "rubric_config.json",
        "sources.md",
        "eval/deepseek_trial_response.json",
        "eval/deepseek_score.json",
    ]
    for rel in required_files:
        assert (TASK_ROOT / rel).is_file(), f"missing deliverable {rel}"

    grader_tree = ast.parse((TASK_ROOT / "tests" / "test_jit_cacheir.py").read_text(encoding="utf-8"))
    test_functions = [node.name for node in grader_tree.body if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")]
    assert len(test_functions) == 7, test_functions


def test_criterion1_reference_solution_passes_grading_tests() -> None:
    """Criterion 1: reference solution makes all seven grading tests pass."""
    candidate = _materialize_reference()
    try:
        shutil.copytree(TASK_ROOT / "tests", candidate / "tests")
        shutil.copy2(TASK_ROOT / "pytest.ini", candidate / "pytest.ini")
        proc = _run_pytest(candidate, ["tests/", "-v", "--tb=short", "-p", "no:cacheprovider"])
        assert proc.returncode == 0, proc.stdout + proc.stderr
        assert "7 passed" in proc.stdout, proc.stdout
        assert not re.search(r"\d+ failed", proc.stdout), proc.stdout
        assert not re.search(r"\d+ error", proc.stdout), proc.stdout
    finally:
        shutil.rmtree(candidate, ignore_errors=True)


def test_grading_tests_fail_on_vulnerable_baseline() -> None:
    """The starter code must fail the security tests (task is not vacuous)."""
    with tempfile.TemporaryDirectory(prefix="jit_baseline_") as tmp:
        root = Path(tmp)
        shutil.copytree(TASK_ROOT / "code", root / "code")
        shutil.copytree(TASK_ROOT / "tests", root / "tests")
        shutil.copy2(TASK_ROOT / "pytest.ini", root / "pytest.ini")
        proc = _run_pytest(root, ["tests/", "-q", "-p", "no:cacheprovider"])
        assert proc.returncode != 0, proc.stdout + proc.stderr
        assert re.search(r"(\d+) failed", proc.stdout), proc.stdout
        failed = int(re.search(r"(\d+) failed", proc.stdout).group(1))
        assert failed >= 5, f"expected at least 5 baseline failures, got {failed}: {proc.stdout}"


def test_criterion2_rubric_covers_four_dimensions_and_no_discretionary() -> None:
    """Criterion 2: weights 30/25/25/20, all checkpoints mapped, no vague entries."""
    config = rubric_mod.load_config(TASK_ROOT / "rubric_config.json")
    assert config["weights"] == {
        "code_quality": 30,
        "test_quality": 25,
        "change_scope": 25,
        "code_style": 20,
    }
    assert sum(config["weights"].values()) == 100

    rubric_md = (TASK_ROOT / "rubric.md").read_text(encoding="utf-8")
    rubric_py = (TASK_ROOT / "rubric.py").read_text(encoding="utf-8")
    for token in ("代码质量", "测试质量", "修改范围", "代码规范", "Blocking Criteria"):
        assert token in rubric_md
    for checkpoint in CHECKPOINT_IDS:
        assert checkpoint in rubric_md, f"rubric.md missing {checkpoint}"
        assert checkpoint in rubric_py, f"rubric.py missing {checkpoint}"
    for fn_name in ("score_code_quality", "score_test_quality", "score_change_scope", "score_code_style"):
        assert f"def {fn_name}" in rubric_py
    assert "酌情" not in rubric_md
    for vague in ("主观打分", "看情况", "视情况给分"):
        assert vague not in rubric_md


def test_criterion2_rubric_separates_reference_and_perturbed() -> None:
    """Criterion 2: executable rubric clearly separates reference and perturbed solutions."""
    reference = _materialize_reference()
    try:
        ref_report = rubric_mod.score_candidate(reference, TASK_ROOT)
    finally:
        shutil.rmtree(reference, ignore_errors=True)
    assert ref_report["blocked"] is False
    assert ref_report["raw_total"] >= 90, ref_report["raw_total"]
    assert ref_report["final_score"] >= 90

    pert_report = rubric_mod.score_candidate(TASK_ROOT / "eval" / "perturbed_candidate", TASK_ROOT)
    assert pert_report["blocked"] is False
    assert pert_report["raw_total"] <= 60, pert_report["raw_total"]
    assert ref_report["final_score"] - pert_report["final_score"] >= 30

    partial_report = rubric_mod.score_candidate(TASK_ROOT / "eval" / "partial_fix_candidate", TASK_ROOT)
    assert partial_report["blocked"] is True
    assert partial_report["final_score"] == 0.0
    assert any("B1_grader_tests_failed" in item for item in partial_report["blocking_failures"])


def test_criterion3_eval_has_model_trial_raw_output_and_score() -> None:
    """Criterion 3: saved raw output of a mainstream strong model + reproducible scoring."""
    meta = json.loads((TASK_ROOT / "eval" / "deepseek_trial_meta.json").read_text(encoding="utf-8"))
    raw_path = TASK_ROOT / meta["raw_response_file"]
    raw = json.loads(raw_path.read_text(encoding="utf-8"))
    assert meta["model_returned"] == "deepseek-chat"
    assert meta["called_at_utc"].endswith("Z")
    assert meta["raw_response_sha256"] == hashlib.sha256(raw_path.read_bytes()).hexdigest()

    text = "".join(block.get("text", "") for block in raw["content"] if block.get("type") == "text")
    assert len(text) > 500
    assert (TASK_ROOT / "eval" / "deepseek_output.txt").read_text(encoding="utf-8") == text
    assert (TASK_ROOT / "eval" / "deepseek_prompt.txt").read_text(encoding="utf-8")

    score = json.loads((TASK_ROOT / "eval" / "deepseek_score.json").read_text(encoding="utf-8"))
    assert score["raw_total"] == 100.0
    assert score["blocked"] is False
    assert score["grader"]["counts"]["passed"] == 7
    assert score["grader"]["counts"]["failed"] == 0
    assert score["dimensions"]["code_quality"]["max_points"] == 30
    assert score["dimensions"]["test_quality"]["max_points"] == 25
    assert score["dimensions"]["change_scope"]["max_points"] == 25
    assert score["dimensions"]["code_style"]["max_points"] == 20

    trial_md = (TASK_ROOT / "eval" / "deepseek_trial.md").read_text(encoding="utf-8")
    for token in ("deepseek-chat", "2026-12-23T03:26:33Z", "deepseek_trial_response.json", "100.0"):
        assert token in trial_md


def test_criterion4_sources_covers_every_delivered_file() -> None:
    """Criterion 4: every file in task/ has a source + licence row in sources.md."""
    sources = (TASK_ROOT / "sources.md").read_text(encoding="utf-8")
    ignored = {"__pycache__", ".pytest_cache", ".git"}
    delivered: list[str] = []
    for path in TASK_ROOT.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(TASK_ROOT)
        if any(part in ignored for part in rel.parts) or rel.suffix == ".pyc":
            continue
        delivered.append(rel.as_posix())
    assert delivered
    missing = [rel for rel in delivered if rel not in sources]
    assert not missing, f"sources.md missing rows for: {missing}"

    for token in ("Apache-2.0", "CC-BY-4.0", "训练", "评测", "再分发", "无真实生产数据"):
        assert token in sources, f"sources.md missing {token!r}"
    for rel in delivered:
        if rel == "tests_meta/test_acceptance.py":
            continue  # this scanner contains the pattern names it looks for
        if rel.endswith((".py", ".yaml", ".yml", ".md", ".json", ".txt", ".ini", ".diff")):
            body = (TASK_ROOT / rel).read_text(encoding="utf-8", errors="ignore")
            assert "ANTHROPIC_AUTH_TOKEN" not in body, rel
            assert not re.search(r"\bsk-[A-Za-z0-9_-]{16,}", body), rel


def test_parameter_carriers_are_configurable_and_not_hardcoded() -> None:
    """Weights live in rubric_config.json; buffer length lives behind JIT_BUF_LEN."""
    # 1) Rubric weights are not hard-coded: a swapped config changes the points.
    config = json.loads((TASK_ROOT / "rubric_config.json").read_text(encoding="utf-8"))
    config["weights"] = {"code_quality": 40, "test_quality": 20, "change_scope": 20, "code_style": 20}
    with tempfile.TemporaryDirectory(prefix="jit_cfg_") as tmp:
        alt = Path(tmp) / "rubric_config.json"
        alt.write_text(json.dumps(config), encoding="utf-8")
        reference = _materialize_reference()
        try:
            report = rubric_mod.score_candidate(reference, TASK_ROOT, config_path=alt)
        finally:
            shutil.rmtree(reference, ignore_errors=True)
    assert report["weights"]["code_quality"] == 40
    assert report["dimensions"]["code_quality"]["max_points"] == 40

    # 2) JIT_BUF_LEN env var changes the default at import time; unset restores 64.
    probe = "from code.jit_cacheir import JitCache; print(JitCache().buf_len)"
    default_proc = subprocess.run(
        [sys.executable, "-c", probe], cwd=str(TASK_ROOT), capture_output=True, text=True, check=False
    )
    env = os.environ.copy()
    env["JIT_BUF_LEN"] = "32"
    env_proc = subprocess.run(
        [sys.executable, "-c", probe], cwd=str(TASK_ROOT), env=env, capture_output=True, text=True, check=False
    )
    assert default_proc.stdout.strip() == "64", default_proc.stderr
    assert env_proc.stdout.strip() == "32", env_proc.stderr

    # 3) AST scan: patch_guard uses cache.buf_len (not a literal 64) and no magic guard width.
    source = (TASK_ROOT / "code" / "jit_cacheir.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    guard = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "patch_guard")
    attrs = {
        node.attr for node in ast.walk(guard) if isinstance(node, ast.Attribute)
    }
    constants = {
        node.value for node in ast.walk(guard) if isinstance(node, ast.Constant) and isinstance(node.value, int)
    }
    assert "buf_len" in attrs
    assert 64 not in constants
