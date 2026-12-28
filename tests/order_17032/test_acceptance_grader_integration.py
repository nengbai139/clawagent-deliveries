"""订单 17032 验收标准 2：参考解通过判分、空提交不通过（真实集成运行）。

需要可用的 PostgreSQL 16 与 Redis 7：
  HARBOR_INTEGRATION_DATABASE_URL=postgresql+psycopg2://harbor:harbor@127.0.0.1:5432/harbor_ecom
  HARBOR_INTEGRATION_REDIS_URL=redis://127.0.0.1:6379/0
  HARBOR_INTEGRATION_APP_PORT=18032
未设置时该集成测试 skip；设置了就真实拉起 uvicorn + locust 跑 5 轮×5s。
"""
from __future__ import annotations

import json
import os

import pytest

from harbor_ecom_perf.grader.run import run_grader

DATABASE_URL = os.getenv("HARBOR_INTEGRATION_DATABASE_URL")
REDIS_URL = os.getenv("HARBOR_INTEGRATION_REDIS_URL")
APP_PORT = os.getenv("HARBOR_INTEGRATION_APP_PORT", "18032")

@pytest.mark.skipif(
    not DATABASE_URL or not REDIS_URL,
    reason="set HARBOR_INTEGRATION_DATABASE_URL / HARBOR_INTEGRATION_REDIS_URL to run",
)
def test_acceptance2_reference_passes_empty_fails(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("REDIS_URL", REDIS_URL)
    monkeypatch.setenv("HARBOR_APP_PORT", APP_PORT)
    monkeypatch.setenv("HARBOR_ROUNDS", "5")
    monkeypatch.setenv("HARBOR_DURATION_SECONDS", "5")
    monkeypatch.setenv("HARBOR_USERS", "100")
    monkeypatch.setenv("HARBOR_APP_WORKERS", "3")
    for name in ("HARBOR_P95_MS_LIMIT", "HARBOR_RPS_MIN", "HARBOR_ERROR_RATE_MAX_PCT"):
        monkeypatch.delenv(name, raising=False)

    reference_path = tmp_path / "reference.json"
    reference = run_grader("reference_solution", report_path=str(reference_path))
    assert reference_path.is_file()
    assert reference["exit_code"] == 0 and reference["passed"] is True
    assert reference["correctness"]["passed"] is True
    assert len(reference["correctness"]["checks"]) >= 10
    assert all(item["passed"] for item in reference["correctness"]["checks"])
    capacity = reference["capacity"]
    assert capacity["passed"] is True
    assert capacity["aggregate"]["p95_ms"]["value"] <= 500.0
    assert capacity["aggregate"]["throughput_rps"]["value"] >= 800.0
    assert capacity["aggregate"]["error_rate_pct"]["value"] <= 0.1
    assert len(capacity["rounds"]) == 5

    empty_path = tmp_path / "empty.json"
    empty = run_grader("empty", report_path=str(empty_path))
    assert empty_path.is_file()
    assert empty["exit_code"] == 1 and empty["passed"] is False
    assert empty["correctness"]["passed"] is True
    assert all(item["passed"] for item in empty["correctness"]["checks"])
    assert empty["capacity"]["passed"] is False
    failed_metrics = [
        name for name, entry in empty["capacity"]["aggregate"].items() if not entry["passed"]
    ]
    assert failed_metrics, "empty baseline unexpectedly satisfied all capacity thresholds"
    # Persist a compact evidence summary for the report reader (no absolute paths).
    summary = {
        "reference": {
            "exit_code": reference["exit_code"],
            "p95_ms": reference["capacity"]["aggregate"]["p95_ms"]["value"],
            "throughput_rps": reference["capacity"]["aggregate"]["throughput_rps"]["value"],
            "error_rate_pct": reference["capacity"]["aggregate"]["error_rate_pct"]["value"],
        },
        "empty": {
            "exit_code": empty["exit_code"],
            "p95_ms": empty["capacity"]["aggregate"]["p95_ms"]["value"],
            "throughput_rps": empty["capacity"]["aggregate"]["throughput_rps"]["value"],
            "error_rate_pct": empty["capacity"]["aggregate"]["error_rate_pct"]["value"],
            "failed_metrics": failed_metrics,
        },
    }
    (tmp_path / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")


def test_acceptance2_unit_contract_target_isolation(tmp_path):
    """Always-on unit companion: empty grading never sees reference solution."""
    from harbor_ecom_perf.grader.config import ROOT
    from harbor_ecom_perf.grader.run import resolve_runtime_dir

    runtime = resolve_runtime_dir(ROOT, "empty", tmp_path)
    copied = (runtime / "src" / "api" / "order.py").read_text(encoding="utf-8")
    workspace = (ROOT / "workspace" / "src" / "api" / "order.py").read_text(encoding="utf-8")
    reference = (ROOT / "reference_solution" / "src" / "api" / "order.py").read_text(encoding="utf-8")
    assert copied == workspace
    assert copied != reference
    assert "redis" not in copied
