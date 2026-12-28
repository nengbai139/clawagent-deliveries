from __future__ import annotations

import pytest
from prometheus_client import CollectorRegistry

from app import ledger_svc, observe


def test_reconcile_updates_p95_and_error_rate_metrics(seeded_db):
    conn, _raw_rows, _history_rows = seeded_db
    registry = CollectorRegistry()
    metrics = observe.ReconcileMetrics(registry=registry, window_size=10)
    result = ledger_svc.reconcile(conn, trace_id="trace-metrics", metrics=metrics)
    conn.commit()

    snapshot = metrics.snapshot()
    assert snapshot["runs"] == 1
    assert snapshot["total_batches"] == 9
    assert snapshot["failed_batches"] == 5
    assert snapshot["error_rate"] == pytest.approx(5 / 9)
    assert snapshot["p95_ms"] == pytest.approx(result["p95_ms"], abs=0.002)
    assert result["p95_ms"] >= 0.0
    assert result["error_rate"] == pytest.approx(5 / 9)

    assert registry.get_sample_value("finobs_reconcile_runs_total") == 1
    assert registry.get_sample_value("finobs_reconcile_batches_total") == 9
    assert registry.get_sample_value("finobs_reconcile_failed_batches_total") == 5
    assert registry.get_sample_value("finobs_reconcile_error_rate") == pytest.approx(5 / 9)
    assert registry.get_sample_value("finobs_reconcile_p95_ms") == pytest.approx(
        result["p95_ms"], abs=0.002
    )
    assert registry.get_sample_value("finobs_reconcile_duration_seconds_count") == 1


def test_metrics_accumulate_cumulative_error_rate_across_runs(seeded_db):
    conn, _raw_rows, _history_rows = seeded_db
    registry = CollectorRegistry()
    metrics = observe.ReconcileMetrics(registry=registry, window_size=10)
    first = ledger_svc.reconcile(conn, metrics=metrics)
    conn.commit()
    second = ledger_svc.reconcile(conn, metrics=metrics)
    conn.commit()

    assert first["error_rate"] == pytest.approx(5 / 9)
    assert second["error_rate"] == pytest.approx(9 / 9)
    snapshot = metrics.snapshot()
    assert snapshot["runs"] == 2
    assert snapshot["total_batches"] == 18
    assert snapshot["failed_batches"] == 14
    assert snapshot["error_rate"] == pytest.approx(14 / 18)
    assert registry.get_sample_value("finobs_reconcile_error_rate") == pytest.approx(14 / 18)
    assert registry.get_sample_value("finobs_reconcile_batches_total") == 18
    assert registry.get_sample_value("finobs_reconcile_failed_batches_total") == 14
    # 2 个样本的 nearest-rank P95 为最大值
    assert snapshot["p95_ms"] == pytest.approx(
        max(first["p95_ms"], second["p95_ms"]), abs=0.002
    )


def test_reconcile_defaults_to_global_metrics_when_none(db):
    before = observe.METRICS.snapshot()
    result = ledger_svc.reconcile(db, trace_id="trace-global", metrics=None)
    db.commit()
    after = observe.METRICS.snapshot()
    assert after["runs"] == before["runs"] + 1
    assert after["total_batches"] == before["total_batches"]
    assert result["trace_id"] == "trace-global"
    assert result["p95_ms"] >= 0.0


def test_reconcile_uses_injected_metrics_instead_of_global(seeded_db):
    conn, _raw_rows, _history_rows = seeded_db
    before = observe.METRICS.snapshot()
    registry = CollectorRegistry()
    metrics = observe.ReconcileMetrics(registry=registry, window_size=5)
    ledger_svc.reconcile(conn, metrics=metrics)
    conn.commit()
    after = observe.METRICS.snapshot()
    assert before["runs"] == after["runs"]
    assert before["total_batches"] == after["total_batches"]
    assert metrics.snapshot()["runs"] == 1
