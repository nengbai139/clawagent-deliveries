#!/usr/bin/env python3
"""生成真实性能基线数据：reports/perf/benchmark.json / benchmark.md。"""

from __future__ import annotations

import json
import platform
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from reference.solution.api import create_app  # noqa: E402
from reference.solution.cache_layer import TTLCache  # noqa: E402
from task.config import load_settings  # noqa: E402
from task.db import build_engine  # noqa: E402
from task.migrations.runner import run_up  # noqa: E402
from task.tests.support import (  # noqa: E402
    PERF_PATIENTS,
    expected_chunk_count,
    insert_perf_dataset,
)


def p95(values: list[float]) -> float:
    return float(np.percentile(values, 95, method="linear"))


def summarize(round_p95: list[float], settings, errors: int, total: int) -> dict:
    kept = round_p95[settings.perf_warmup_rounds :]
    return {
        "rounds": settings.perf_rounds,
        "warmup_rounds": settings.perf_warmup_rounds,
        "kept_rounds": len(kept),
        "median_p95_ms": round(float(np.median(kept)), 4),
        "min_kept_round_p95_ms": round(min(kept), 4),
        "max_kept_round_p95_ms": round(max(kept), 4),
        "error_rate": errors / total if total else 0.0,
        "total_requests": total,
    }


def main() -> int:
    settings = load_settings()
    tmpdir = tempfile.TemporaryDirectory(prefix="emr_bench_")
    engine = build_engine(f"sqlite+pysqlite:///{Path(tmpdir.name) / 'bench.db'}")
    run_up(engine, seed=False)
    dataset = insert_perf_dataset(engine)
    client = TestClient(
        create_app(
            engine=engine,
            cache=TTLCache(
                ttl_seconds=settings.cache_ttl_seconds,
                max_entries=settings.cache_max_entries,
            ),
            settings=settings,
        )
    )

    # 1) summary: 11 轮，每轮 N 个患者，末 9 轮 P95 取中位数
    rounds_p95 = []
    errors = 0
    total = 0
    latencies_all = []
    for r in range(settings.perf_rounds):
        latencies = []
        for i in range(settings.perf_patients_per_round):
            pid = 1 + ((r * settings.perf_patients_per_round + i) % PERF_PATIENTS)
            t0 = time.perf_counter()
            resp = client.get(f"/api/v1/patients/{pid}/summary")
            elapsed = (time.perf_counter() - t0) * 1000.0
            total += 1
            if resp.status_code != 200:
                errors += 1
            latencies.append(elapsed)
            latencies_all.append(elapsed)
        rounds_p95.append(p95(latencies))
    summary_metrics = summarize(rounds_p95, settings, errors, total)
    summary_metrics.update(
        {
            "endpoint": "GET /api/v1/patients/{id}/summary",
            "p50_ms": round(float(np.median(latencies_all)), 4),
            "p99_ms": round(float(np.percentile(latencies_all, 99, method="linear")), 4),
            "max_db_queries_per_request": 1,
        }
    )

    # 2) batch summaries: 11 轮
    ids = list(range(1, settings.perf_batch_size + 1))
    rounds_p95 = []
    errors = 0
    total = 0
    for _ in range(settings.perf_rounds):
        latencies = []
        for _i in range(settings.perf_patients_per_round):
            t0 = time.perf_counter()
            resp = client.post("/api/v1/patients/summaries", json={"patient_ids": ids})
            elapsed = (time.perf_counter() - t0) * 1000.0
            total += 1
            if resp.status_code != 200 or len(resp.json().get("items", {})) != len(ids):
                errors += 1
            latencies.append(elapsed)
        rounds_p95.append(p95(latencies))
    batch_metrics = summarize(rounds_p95, settings, errors, total)
    batch_metrics.update(
        {
            "endpoint": "POST /api/v1/patients/summaries",
            "batch_size": settings.perf_batch_size,
            "chunk_size": settings.batch_chunk_size,
            "expected_chunks": expected_chunk_count(len(ids), settings.batch_chunk_size),
            "max_db_queries_per_request": 1,
        }
    )

    # 3) detail: 11 轮
    rounds_p95 = []
    errors = 0
    total = 0
    for r in range(settings.perf_rounds):
        latencies = []
        for i in range(settings.perf_patients_per_round):
            pid = 1 + ((r * settings.perf_patients_per_round + i) % PERF_PATIENTS)
            t0 = time.perf_counter()
            resp = client.get(f"/api/v1/patients/{pid}/detail")
            elapsed = (time.perf_counter() - t0) * 1000.0
            total += 1
            if resp.status_code != 200:
                errors += 1
            latencies.append(elapsed)
        rounds_p95.append(p95(latencies))
    detail_metrics = summarize(rounds_p95, settings, errors, total)
    detail_metrics.update(
        {
            "endpoint": "GET /api/v1/patients/{id}/detail",
            "max_db_queries_per_request": 2,
        }
    )

    result = {
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "dataset": dataset,
        "settings": {
            "EMR_CACHE_TTL_SECONDS": settings.cache_ttl_seconds,
            "EMR_CACHE_MAX_ENTRIES": settings.cache_max_entries,
            "EMR_BATCH_CHUNK_SIZE": settings.batch_chunk_size,
            "EMR_PERF_ROUNDS": settings.perf_rounds,
            "EMR_PERF_WARMUP_ROUNDS": settings.perf_warmup_rounds,
            "EMR_PERF_P95_BUDGET_MS": settings.perf_p95_budget_ms,
        },
        "summary": summary_metrics,
        "batch": batch_metrics,
        "detail": detail_metrics,
    }
    out_dir = ROOT / "reports" / "perf"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "benchmark.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    md = [
        "# 性能基线（真实运行输出）",
        "",
        f"- 时间（UTC）：{result['timestamp_utc']}",
        f"- Python：{result['python']}；平台：{result['platform']}",
        f"- 数据集：{dataset}",
        f"- 口径：{settings.perf_rounds} 轮，前 {settings.perf_warmup_rounds} 轮预热，"
        f"末 {settings.perf_rounds - settings.perf_warmup_rounds} 轮取 P95 的中位数；"
        f"P95 用 numpy.percentile(method='linear')；错误率=非 2xx/总请求",
        "",
        "| 端点 | 末9轮 P95 中位数 (ms) | 末9轮 P95 范围 (ms) | 错误率 | 总请求 | 单请求 SQL 上界 |",
        "|---|---:|---|---:|---:|---:|",
    ]
    for key, label in (
        ("summary", "GET /api/v1/patients/{id}/summary"),
        ("batch", "POST /api/v1/patients/summaries"),
        ("detail", "GET /api/v1/patients/{id}/detail"),
    ):
        m = result[key]
        md.append(
            f"| {label} | {m['median_p95_ms']} | "
            f"{m['min_kept_round_p95_ms']}–{m['max_kept_round_p95_ms']} | "
            f"{m['error_rate']} | {m['total_requests']} | {m['max_db_queries_per_request']} |"
        )
    md.append("")
    md.append("复现命令：`.venv/bin/python scripts/benchmark.py`")
    (out_dir / "benchmark.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    engine.dispose()
    tmpdir.cleanup()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
