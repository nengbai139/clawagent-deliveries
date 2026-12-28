from __future__ import annotations

import pytest
from prometheus_client import CollectorRegistry

from app import observe


def test_compute_p95_nearest_rank():
    assert observe.compute_p95([]) == 0.0
    assert observe.compute_p95([42]) == 42.0
    assert observe.compute_p95(range(1, 21)) == 19.0
    assert observe.compute_p95(range(1, 101)) == 95.0
    assert observe.compute_p95([1, 2, 3]) == 3.0
    assert observe.compute_p95([5, 5, 5, 5, 100]) == 100.0
    assert observe.compute_p95([30, 10, 20]) == 30.0


def test_compute_error_rate():
    assert observe.compute_error_rate(0, 0) == 0.0
    assert observe.compute_error_rate(0, 5) == 0.0
    assert observe.compute_error_rate(1, 4) == 0.25
    assert observe.compute_error_rate(3, 3) == 1.0
    with pytest.raises(ValueError, match="failed and total must be >= 0"):
        observe.compute_error_rate(-1, 4)
    with pytest.raises(ValueError, match="failed and total must be >= 0"):
        observe.compute_error_rate(1, -4)
    with pytest.raises(ValueError, match="failed cannot exceed total"):
        observe.compute_error_rate(5, 4)


def test_reconcile_metrics_updates_prometheus_samples():
    registry = CollectorRegistry()
    metrics = observe.ReconcileMetrics(registry=registry, window_size=2)

    first = metrics.record(100.0, failed=0, total=1)
    assert first["runs"] == 1
    assert first["total_batches"] == 1
    assert first["failed_batches"] == 0
    assert first["error_rate"] == 0.0
    assert first["p95_ms"] == 100.0
    assert first["run_error_rate"] == 0.0

    second = metrics.record(1.0, failed=1, total=4)
    assert second["runs"] == 2
    assert second["total_batches"] == 5
    assert second["failed_batches"] == 1
    assert second["error_rate"] == pytest.approx(0.2)
    assert second["p95_ms"] == 100.0  # 最近 2 次 [100, 1] 的 nearest-rank P95 为 100
    assert second["run_error_rate"] == pytest.approx(0.25)

    third = metrics.record(2.0, failed=1, total=3)
    assert third["runs"] == 3
    assert third["total_batches"] == 8
    assert third["failed_batches"] == 2
    assert third["error_rate"] == pytest.approx(0.25)
    assert third["p95_ms"] == 2.0  # 滑窗只保留最近 2 次 [1, 2]
    assert third["window_size"] == 2
    assert set(third) == {
        "runs",
        "total_batches",
        "failed_batches",
        "error_rate",
        "p95_ms",
        "window_size",
        "run_error_rate",
    }

    assert registry.get_sample_value("finobs_reconcile_runs_total") == 3
    assert registry.get_sample_value("finobs_reconcile_batches_total") == 8
    assert registry.get_sample_value("finobs_reconcile_failed_batches_total") == 2
    assert registry.get_sample_value("finobs_reconcile_error_rate") == pytest.approx(0.25)
    assert registry.get_sample_value("finobs_reconcile_p95_ms") == pytest.approx(2.0)
    assert registry.get_sample_value("finobs_reconcile_duration_seconds_count") == 3
    assert registry.get_sample_value("finobs_reconcile_duration_seconds_sum") == pytest.approx(
        0.103
    )
    rendered = metrics.render()
    assert "# HELP finobs_reconcile_runs_total Total reconciliation runs" in rendered
    assert "# HELP finobs_reconcile_batches_total Total reconciled batches" in rendered
    assert "# HELP finobs_reconcile_failed_batches_total Total rejected/failed batches" in rendered
    assert (
        "# HELP finobs_reconcile_duration_seconds Reconciliation run duration in seconds"
        in rendered
    )
    assert (
        "# HELP finobs_reconcile_p95_ms "
        "P95 reconciliation duration in milliseconds (nearest-rank, sliding window)"
        in rendered
    )
    assert (
        "# HELP finobs_reconcile_error_rate Cumulative failed batches divided by total batches"
        in rendered
    )


def test_reconcile_metrics_validates_arguments():
    registry = CollectorRegistry()
    with pytest.raises(ValueError, match="window_size must be >= 1"):
        observe.ReconcileMetrics(registry=registry, window_size=0)
    metrics = observe.ReconcileMetrics(registry=registry, window_size=1)
    assert metrics.window_size == 1
    zero = metrics.record(0.0, failed=0, total=1)
    assert zero["runs"] == 1
    assert zero["p95_ms"] == 0.0
    with pytest.raises(ValueError, match="duration_ms must be >= 0"):
        metrics.record(-1.0, failed=0, total=1)
    with pytest.raises(ValueError, match="failed cannot exceed total"):
        metrics.record(1.0, failed=3, total=2)
    assert metrics.snapshot()["runs"] == 1


def test_default_metrics_exposed_in_default_registry():
    snapshot = observe.METRICS.record(5.0, failed=0, total=1)
    assert snapshot["runs"] >= 1
    rendered = observe.METRICS.render()
    assert "finobs_reconcile_error_rate" in rendered
    assert "finobs_reconcile_p95_ms" in rendered
    assert observe.METRICS.registry.get_sample_value("finobs_reconcile_p95_ms") is not None


def test_metrics_prefix_is_configurable():
    registry = CollectorRegistry()
    metrics = observe.ReconcileMetrics(registry=registry, window_size=3, prefix="custom")
    metrics.record(1.0, failed=0, total=2)
    rendered = metrics.render()
    assert "custom_reconcile_runs_total 1.0" in rendered
    assert "custom_reconcile_batches_total 2.0" in rendered
    assert "finobs_reconcile_runs_total" not in rendered
