"""订单 17032 验收标准 1/2 的离线可复现测试（无需 PostgreSQL / Redis / Docker）。

评审在全新克隆上装完 `harbor_ecom_perf/requirements.txt` 后，直接运行本文件即可；
不设置任何 HARBOR_INTEGRATION_* 环境变量，也不会联网或访问外部服务。
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

HARBOR = Path(__file__).resolve().parents[2] / "harbor_ecom_perf"
OFFLINE_SUITE = HARBOR / "tests" / "test_offline_integration.py"


def _run_offline_suite() -> subprocess.CompletedProcess:
    env = os.environ.copy()
    for name in list(env):
        if name.startswith("HARBOR_INTEGRATION_") or name in {"DATABASE_URL", "REDIS_URL", "HARBOR_APP_PORT"}:
            env.pop(name, None)
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            str(OFFLINE_SUITE.relative_to(HARBOR.parent)),
            "-q",
            "-p",
            "no:cacheprovider",
        ],
        cwd=str(HARBOR.parent),
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_acceptance1_offline_suite_runs_without_external_services():
    assert OFFLINE_SUITE.is_file()
    source = OFFLINE_SUITE.read_text(encoding="utf-8")
    assert "fakeredis" in source
    assert "sqlite3" in source
    assert "workspace" in source and "reference_solution" in source
    assert "psycopg2.connect" not in source
    assert "redis.Redis.from_url" not in source

    proc = _run_offline_suite()
    output = proc.stdout + proc.stderr
    assert proc.returncode == 0, output
    assert "passed" in output and "failed" not in output.lower()
    assert "skipped" not in output.lower()


def test_acceptance2_offline_reference_vs_baseline_paths_and_verdict():
    source = OFFLINE_SUITE.read_text(encoding="utf-8")
    for function in [
        "def test_workspace_offline_order_flow_without_external_services",
        "def test_reference_offline_order_flow_cache_warm_and_hit",
        "def test_reference_offline_duplicate_409_restores_redis_stock",
        "def test_reference_offline_db_failure_rolls_back_and_restores_redis",
        "def test_offline_grader_capacity_verdict_without_services",
    ]:
        assert function in source

    from harbor_ecom_perf.grader.checks.capacity_check import (
        RoundSample,
        Thresholds,
        evaluate_rounds,
    )

    thresholds = Thresholds(
        p95_ms_limit=500.0,
        rps_min=800.0,
        error_rate_max_pct=0.1,
        rounds=5,
    )
    reference_like = [
        RoundSample(requests=4360, failures=0, p95_ms=140.0, rps=1088.0)
        for _ in range(5)
    ]
    baseline_like = [
        RoundSample(requests=350, failures=14, p95_ms=3200.0, rps=61.8)
        for _ in range(5)
    ]
    assert evaluate_rounds(reference_like, thresholds)["passed"] is True
    assert evaluate_rounds(baseline_like, thresholds)["passed"] is False
