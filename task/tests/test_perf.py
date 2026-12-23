"""性能与容量判分：11 轮取后 9 轮中位数、numpy 插值 P95、错误率、查询数上界。"""

from __future__ import annotations

import json
import math
import time

import numpy as np

from task.tests.conftest import StatementCounter, make_client
from task.tests.support import (
    PERF_PATIENTS,
    expected_chunk_count,
    round_robin_patient_ids,
)


def _p95(values: list[float]) -> float:
    return float(np.percentile(values, 95, method="linear"))


def _summarize(round_p95: list[float], settings) -> tuple[float, list[float]]:
    kept = round_p95[settings.perf_warmup_rounds :]
    assert len(kept) == settings.perf_rounds - settings.perf_warmup_rounds
    return float(np.median(kept)), kept


def test_summary_p95_latency_and_error_rate(perf_engine, solution, settings):
    client = make_client(perf_engine, solution, settings_obj=settings)
    counter = StatementCounter(perf_engine)
    round_p95: list[float] = []
    errors = 0
    total = 0
    max_queries = 0
    all_latencies: list[float] = []
    try:
        for r in range(settings.perf_rounds):
            latencies: list[float] = []
            for i in range(settings.perf_patients_per_round):
                pid = 1 + ((r * settings.perf_patients_per_round + i) % PERF_PATIENTS)
                counter.reset()
                t0 = time.perf_counter()
                resp = client.get(f"/api/v1/patients/{pid}/summary")
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                total += 1
                if resp.status_code != 200:
                    errors += 1
                else:
                    body = resp.json()
                    assert body["id"] == pid
                    assert body["obs_count"] > 0
                    max_queries = max(max_queries, counter.count)
                latencies.append(elapsed_ms)
                all_latencies.append(elapsed_ms)
            round_p95.append(_p95(latencies))
    finally:
        counter.close()

    median_p95, kept = _summarize(round_p95, settings)
    error_rate = errors / total
    print(
        "PERF_SUMMARY "
        + json.dumps(
            {
                "endpoint": "GET /api/v1/patients/{id}/summary",
                "rounds": settings.perf_rounds,
                "warmup_rounds": settings.perf_warmup_rounds,
                "kept_rounds": len(kept),
                "median_p95_ms": round(median_p95, 4),
                "p50_ms": round(float(np.median(all_latencies)), 4),
                "p99_ms": round(float(np.percentile(all_latencies, 99, method="linear")), 4),
                "error_rate": error_rate,
                "total_requests": total,
                "max_db_queries_per_request": max_queries,
            },
            sort_keys=True,
        )
    )
    assert error_rate <= settings.perf_error_budget
    assert median_p95 <= settings.perf_p95_budget_ms
    assert max_queries <= 1  # 预计算列 + 缓存：每条请求至多 1 条 SQL


def test_batch_summaries_p95_and_query_budget(perf_engine, solution, settings):
    client = make_client(perf_engine, solution, settings_obj=settings)
    counter = StatementCounter(perf_engine)
    ids = list(range(1, settings.perf_batch_size + 1))
    expected_chunks = expected_chunk_count(len(ids), settings.batch_chunk_size)
    round_p95: list[float] = []
    errors = 0
    total = 0
    max_queries = 0
    try:
        for _ in range(settings.perf_rounds):
            latencies: list[float] = []
            for _i in range(settings.perf_patients_per_round):
                counter.reset()
                t0 = time.perf_counter()
                resp = client.post("/api/v1/patients/summaries", json={"patient_ids": ids})
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                total += 1
                if resp.status_code != 200:
                    errors += 1
                else:
                    body = resp.json()
                    assert len(body["items"]) == settings.perf_batch_size
                    assert body["missing_ids"] == []
                    max_queries = max(max_queries, counter.count)
                latencies.append(elapsed_ms)
            round_p95.append(_p95(latencies))
    finally:
        counter.close()

    median_p95, kept = _summarize(round_p95, settings)
    error_rate = errors / total
    print(
        "PERF_BATCH "
        + json.dumps(
            {
                "endpoint": "POST /api/v1/patients/summaries",
                "batch_size": settings.perf_batch_size,
                "chunk_size": settings.batch_chunk_size,
                "expected_chunks": expected_chunks,
                "rounds": settings.perf_rounds,
                "kept_rounds": len(kept),
                "median_p95_ms": round(median_p95, 4),
                "error_rate": error_rate,
                "total_requests": total,
                "max_db_queries_per_request": max_queries,
            },
            sort_keys=True,
        )
    )
    assert error_rate <= settings.perf_error_budget
    assert median_p95 <= settings.perf_p95_budget_ms
    assert max_queries <= expected_chunks  # 分块批量 IN，禁止 N+1


def test_detail_p95_and_two_query_budget(perf_engine, solution, settings):
    client = make_client(perf_engine, solution, settings_obj=settings)
    counter = StatementCounter(perf_engine)
    round_p95: list[float] = []
    errors = 0
    total = 0
    max_queries = 0
    try:
        for r in range(settings.perf_rounds):
            latencies: list[float] = []
            for i in range(settings.perf_patients_per_round):
                pid = 1 + ((r * settings.perf_patients_per_round + i) % PERF_PATIENTS)
                counter.reset()
                t0 = time.perf_counter()
                resp = client.get(f"/api/v1/patients/{pid}/detail")
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                total += 1
                if resp.status_code != 200:
                    errors += 1
                else:
                    body = resp.json()
                    assert len(body["recent_observations"]) == settings.recent_obs_limit
                    assert body["summary"]["id"] == pid
                    max_queries = max(max_queries, counter.count)
                latencies.append(elapsed_ms)
            round_p95.append(_p95(latencies))
    finally:
        counter.close()

    median_p95, kept = _summarize(round_p95, settings)
    error_rate = errors / total
    print(
        "PERF_DETAIL "
        + json.dumps(
            {
                "endpoint": "GET /api/v1/patients/{id}/detail",
                "rounds": settings.perf_rounds,
                "kept_rounds": len(kept),
                "median_p95_ms": round(median_p95, 4),
                "error_rate": error_rate,
                "total_requests": total,
                "max_db_queries_per_request": max_queries,
            },
            sort_keys=True,
        )
    )
    assert error_rate <= settings.perf_error_budget
    assert median_p95 <= settings.perf_p95_budget_ms
    assert max_queries <= 2  # 摘要 + 最近观测，各 1 条


def test_batch_capacity_chunk_bound_at_scale(perf_engine, solution, settings):
    client = make_client(perf_engine, solution, settings_obj=settings)
    counter = StatementCounter(perf_engine)
    ids = list(range(1, 1201))  # 1200 个 id，其中 150 个存在
    expected_chunks = expected_chunk_count(len(ids), settings.batch_chunk_size)
    try:
        counter.reset()
        resp = client.post("/api/v1/patients/summaries", json={"patient_ids": ids})
        statements = counter.count
        param_counts = list(counter.parameter_counts)
    finally:
        counter.close()
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["items"]) == PERF_PATIENTS
    assert len(body["missing_ids"]) == 1200 - PERF_PATIENTS
    assert statements == expected_chunks
    assert max(param_counts) <= settings.batch_chunk_size
    assert expected_chunks == math.ceil(1200 / settings.batch_chunk_size)
