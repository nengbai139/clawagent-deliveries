"""Acceptance criterion 1: a complete cryptography-library security-patching task."""

from __future__ import annotations

from tests.order_22630.conftest import TASK_ROOT

REQUIRED_FILES = [
    "TASK.md",
    "SOURCES.md",
    "LICENSE.md",
    "AUDIT.md",
    "requirements.txt",
    "workspace/Cargo.toml",
    "workspace/Cargo.lock",
    "workspace/rust-toolchain.toml",
    "workspace/src/lib.rs",
    "workspace/src/rsa_padding.rs",
    "workspace/src/aes_ctr.rs",
    "workspace/src/constcmp.rs",
    "workspace/tests/oracle_test.rs",
    "workspace/tests/ctr_test.rs",
    "workspace/tests/constcmp_test.rs",
    "reference_solution/src/rsa_padding.rs",
    "reference_solution/src/aes_ctr.rs",
    "reference_solution/src/constcmp.rs",
    "verifier/run.py",
    "verifier/checks.py",
    "verifier/rubric.yaml",
    "verifier/hidden_tests/oracle_hidden.rs",
    "verifier/hidden_tests/ctr_hidden.rs",
    "verifier/hidden_tests/constcmp_hidden.rs",
    "assets/run_model_trial.py",
    "assets/model_trial_deepseek_flash.json",
]


def test_deliverable_file_inventory_complete():
    missing = [rel for rel in REQUIRED_FILES if not (TASK_ROOT / rel).is_file()]
    assert missing == [], f"missing deliverable files: {missing}"


def test_task_statement_has_task_environment_reference_rubric_and_blocking(rubric):
    task_md = (TASK_ROOT / "TASK.md").read_text(encoding="utf-8")
    for heading in ("## 1. 任务", "## 2. 环境", "## 5. Blocking Criteria", "## 6. Rubric", "## 7. 参考解"):
        assert heading in task_md, f"TASK.md missing section {heading}"
    assert "Rust" in task_md and "1.75.0" in task_md
    assert "Python" in task_md and "3.10+" in task_md and "PyYAML" in task_md
    assert "reference_solution" in task_md
    for criterion in rubric["blocking_criteria"]:
        assert criterion["id"] in task_md, f"blocking criterion {criterion['id']} not in TASK.md"
    for defect in ("rsa_padding.rs", "aes_ctr.rs", "constcmp.rs"):
        assert defect in task_md


def test_vulnerable_workspace_compiles_and_all_three_tests_expose_defects(
    vulnerable_workspace_results,
):
    results = vulnerable_workspace_results
    assert set(results) == {"oracle", "ctr_wrap", "constant_time"}
    for item, outcome in results.items():
        assert outcome["compiled"], f"{item} did not compile: {outcome['tail']}"
        assert not outcome["ok"], f"{item} tests unexpectedly passed on vulnerable workspace"
        assert outcome["failed"] >= 1, f"{item} exposed no failing test"
        assert outcome["total"] >= 3


def test_verifier_scores_empty_submission_zero_and_reference_100(
    empty_report, reference_report
):
    assert empty_report["blocking_passed"] is False
    assert empty_report["total"] == 0
    assert empty_report["raw_total"] == 45
    assert empty_report["passed"] is False
    failed_blocking = {b["id"] for b in empty_report["blocking"] if not b["passed"]}
    assert {"hidden_tests_pass", "public_tests_pass"} <= failed_blocking
    assert empty_report["dimensions"]["code_quality"]["score"] == 0
    assert empty_report["dimensions"]["test_quality"]["score"] == 0

    assert reference_report["blocking_passed"] is True
    assert reference_report["raw_total"] == 100
    assert reference_report["total"] == 100
    assert reference_report["passed"] is True
    assert reference_report["error_rate"] == 0.0
    assert all(b["passed"] for b in reference_report["blocking"])
    for dim in reference_report["dimensions"].values():
        assert dim["score"] == dim["max_points"] == 25


def test_reference_solution_touches_only_target_files(reference_report):
    changed = reference_report["dimensions"]["change_scope"]["changed_files"]
    assert {c["path"] for c in changed} == {
        "src/rsa_padding.rs",
        "src/aes_ctr.rs",
        "src/constcmp.rs",
    }
    assert reference_report["dimensions"]["change_scope"]["non_target_changed_lines"] == 0
    assert all(c["is_target"] for c in changed)
