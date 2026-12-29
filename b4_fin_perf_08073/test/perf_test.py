from __future__ import annotations

from conftest import checks


def test_recent_entries_query_uses_composite_index_and_p95_within_limit(candidate_root):
    result = checks.run_check("perf", candidate_root)
    assert result["passed"], result
    detail = result["detail"]
    assert detail["composite_index_names"], detail
    assert detail["plan_uses_composite_index"] is True
    assert detail["seq_scan_in_plan"] is False
    assert detail["rows_returned"] == 50
    assert detail["sorted_desc"] is True
    assert detail["runs"] == 10
    assert detail["seeded_rows"] == checks.PERF_SEED_ROWS
    assert detail["p95_ms"] is not None
    assert detail["p95_ms"] <= detail["p95_limit_ms"]


def test_cached_balance_invalidated_after_commit(candidate_root):
    result = checks.run_check("cache", candidate_root)
    assert result["passed"], result
    detail = result["detail"]
    assert detail["seed_balance_cents"] == 1000
    assert detail["cached_before_post_cents"] == 1000
    assert detail["post_returned_balance_cents"] == 1500
    assert detail["fresh_read_balance_cents"] == detail["expected_balance_cents"] == 1500


def test_workspace_baseline_perf_and_cache_are_broken(workspace_root):
    perf = checks.run_check("perf", workspace_root)
    assert perf["passed"] is False, perf
    perf_detail = perf["detail"]
    assert perf_detail["composite_index_names"] == []
    assert perf_detail["plan_uses_composite_index"] is False

    cache = checks.run_check("cache", workspace_root)
    assert cache["passed"] is False, cache
    cache_detail = cache["detail"]
    assert cache_detail["fresh_read_balance_cents"] == 1000
    assert cache_detail["expected_balance_cents"] == 1500
