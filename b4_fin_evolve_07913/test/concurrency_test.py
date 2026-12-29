from __future__ import annotations

from conftest import checks


def test_cross_module_posting_updates_ledger_balance_and_journal_lines(
    workspace_root, candidate_src
):
    result = checks.run_check("cross_module", workspace_root, candidate_src)
    assert result["passed"], result
    detail = result["detail"]
    assert detail["ledger_rows"] == 2
    assert detail["balance_cents"] == 7500
    assert detail["journal_line_rows"] == 4
    assert detail["debit_total_cents"] == detail["credit_total_cents"] == 17500
    assert detail["double_entry_ok"] is True
    assert detail["returns_ok"] is True


def test_concurrency_ten_rounds_preserves_balance_and_meets_p95_and_error_rate(
    workspace_root, candidate_src
):
    result = checks.run_check("concurrency", workspace_root, candidate_src)
    assert result["passed"], result
    detail = result["detail"]
    assert detail["rounds"] == 10
    assert detail["workers"] == 8
    assert detail["total_requests"] == 80
    assert detail["completed"] == 80
    assert detail["error_rate"] <= detail["error_rate_threshold"] <= 0.05
    assert detail["p95_ms"] <= detail["p95_limit_ms"] <= 500.0
    assert detail["actual_balance_cents"] == detail["expected_balance_cents"] == 8000
    assert detail["ledger_entry_count"] == 80
    assert detail["journal_line_count"] == 160


def test_unique_conflict_rolls_back_whole_transaction_and_journal_lines(
    workspace_root, candidate_src
):
    result = checks.run_check("rollback", workspace_root, candidate_src)
    assert result["passed"], result
    detail = result["detail"]
    baseline = detail["baseline_snapshot"]
    assert baseline == {"ledger_entries": 1, "journal_lines": 2, "balance_cents": 1000}
    assert detail["duplicate_voucher_conflict"] is True
    assert detail["duplicate_voucher_exception"] == "PostingConflict"
    assert detail["journal_unique_conflict"] is True
    assert detail["journal_exception"] == "PostingConflict"
    assert detail["journal_after"] == baseline
    assert detail["balance_unique_conflict"] is True
    assert detail["balance_exception"] == "PostingConflict"
    assert detail["balance_after"] == baseline
    assert detail["posting_conflict_class_present"] is True
