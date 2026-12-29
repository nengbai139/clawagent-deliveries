"""评分区分度与变异杀死率测试（对应验收标准 3/4）。"""

from __future__ import annotations

from verifier import checks, mock_client


def test_empty_submission_scores_zero():
    outcomes, score = checks.run_all_checks(mock_client.WORKSPACE_DIR)
    assert len(outcomes) == 7
    assert score == 0
    failed = {outcome.name for outcome in outcomes if not outcome.passed}
    assert {
        "check_2_bearer_auth",
        "check_3_pagination",
        "check_4_idempotency",
        "check_5_ui_bridge",
        "check_6_regression_contracts",
    }.issubset(failed)


def test_reference_solution_scores_full():
    outcomes, score = checks.run_all_checks(mock_client.REFERENCE_DIR)
    assert len(outcomes) == 7
    assert score == 100
    assert all(outcome.passed for outcome in outcomes)


def test_mutation_kill_rate_is_one():
    outcome = checks.run_check_7_mutation_kill_rate()
    assert outcome.passed
    assert outcome.metrics["killed"] == 5
    assert outcome.metrics["total"] == 5
    assert outcome.metrics["kill_rate"] == 1.0
    assert all(
        detail["status"] == "KILLED" for detail in outcome.metrics["details"]
    )
