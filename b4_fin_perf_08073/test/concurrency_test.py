from __future__ import annotations

from conftest import checks


def test_concurrent_posting_preserves_balance_and_error_rate(candidate_root):
    result = checks.run_check("concurrency", candidate_root)
    assert result["passed"], result
    detail = result["detail"]
    assert detail["workers"] == checks.CONCURRENCY_WORKERS == 10
    assert detail["rounds"] == checks.CONCURRENCY_ROUNDS == 10
    assert detail["total_requests"] == 100
    assert detail["error_rate"] <= detail["error_rate_threshold"] <= 0.002
    assert detail["final_balance_cents"] == detail["expected_balance_cents"] == 10000
    assert detail["ledger_count"] == detail["expected_ledger_count"] == 100
    assert detail["p95_ms"] is not None
    assert detail["p95_ms"] <= detail["p95_limit_ms"]
    assert detail["credit_ok"] is True


def test_duplicate_voucher_raises_posting_conflict_and_rolls_back(candidate_root):
    result = checks.run_check("concurrency", candidate_root)
    assert result["passed"], result
    detail = result["detail"]
    assert detail["duplicate_exception"] == "PostingConflict"
    assert detail["duplicate_conflict_ok"] is True
    assert detail["rollback_ok"] is True
    assert detail["balance_after_duplicate_cents"] == 9600
    assert detail["ledger_count_after_duplicate"] == 101


def test_batch_posting_aggregates_balance_delta(candidate_root):
    result = checks.run_check("concurrency", candidate_root)
    assert result["passed"], result
    detail = result["detail"]
    assert detail["batch_ok"] is True
    assert detail["batch_balance_cents"] == 9660
    assert detail["batch_ledger_count"] == 103
