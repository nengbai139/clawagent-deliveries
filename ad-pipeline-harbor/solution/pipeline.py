#!/usr/bin/env python3
"""广告投放数据管道 · 参考解聚合脚本。

从迁移后的 advertisers / campaigns / impressions 表聚合投放指标：
- 重复 impression_id 只保留 row_id 最小的一条，其余跳过并记 WARNING 日志；
- campaign_id 不存在的孤儿曝光跳过并记 WARNING 日志；
- 默认执行 5 轮聚合取中位数，P95 延迟用 numpy.percentile 计算；
- 结果写入 pipeline_runs，诊断信息写入 pipeline_logs。
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from typing import Any, Callable

import numpy as np

DEFAULT_ROUNDS = 5
ROUNDS_ENV = "AD_PIPELINE_ROUNDS"
METRIC_KEYS = ("impressions", "clicks", "conversions", "cost_cents", "ctr", "cpa_cents")


class PipelineError(RuntimeError):
    """管道执行期间的业务错误。"""


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _iso_now(now: Any) -> str:
    if now is None:
        return _utc_now()
    if callable(now):
        return _iso_now(now())
    if isinstance(now, datetime):
        return now.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    return str(now)


def resolve_default_rounds() -> int:
    raw = os.environ.get(ROUNDS_ENV)
    if raw is None or raw.strip() == "":
        return DEFAULT_ROUNDS
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{ROUNDS_ENV} must be an integer, got {raw!r}") from exc
    if value < 1:
        raise ValueError(f"{ROUNDS_ENV} must be >= 1, got {value}")
    return value


def compute_p95(latencies_ms: list[float]) -> float:
    if not latencies_ms:
        return 0.0
    return float(np.percentile(np.asarray(latencies_ms, dtype=float), 95))


def _connect(db_path: str | os.PathLike[str]) -> sqlite3.Connection:
    path = Path(db_path)
    if not path.is_file():
        raise FileNotFoundError(f"database not found: {db_path}")
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    return conn


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name = ?", (name,)
    ).fetchone()
    return row is not None


def aggregate_campaign_metrics(
    conn: sqlite3.Connection,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """单轮聚合：返回 (metrics, diagnostics)。不修改数据库。"""
    for required in ("campaigns", "impressions"):
        if not _table_exists(conn, required):
            raise PipelineError(f"required table missing: {required}; run migrate.py up first")

    total_rows = conn.execute("SELECT COUNT(*) FROM impressions").fetchone()[0]
    distinct_ids = conn.execute(
        "SELECT COUNT(DISTINCT impression_id) FROM impressions"
    ).fetchone()[0]
    duplicate_impression_ids = [
        row[0]
        for row in conn.execute(
            "SELECT impression_id FROM impressions GROUP BY impression_id "
            "HAVING COUNT(*) > 1 ORDER BY impression_id"
        ).fetchall()
    ]
    missing_campaign_ids = [
        row[0]
        for row in conn.execute(
            "SELECT DISTINCT i.campaign_id FROM impressions AS i "
            "LEFT JOIN campaigns AS c ON c.campaign_id = i.campaign_id "
            "WHERE c.campaign_id IS NULL ORDER BY i.campaign_id"
        ).fetchall()
    ]
    duplicate_extra_rows = total_rows - distinct_ids
    orphan_rows = conn.execute(
        "SELECT COUNT(*) FROM impressions AS i "
        "LEFT JOIN campaigns AS c ON c.campaign_id = i.campaign_id "
        "WHERE c.campaign_id IS NULL"
    ).fetchone()[0]

    rows = conn.execute(
        """
        WITH dedup AS (
            SELECT impression_id, campaign_id, cost_cents, clicks, conversions,
                   ROW_NUMBER() OVER (PARTITION BY impression_id ORDER BY row_id) AS rn
            FROM impressions
        )
        SELECT c.campaign_id, c.advertiser_id, c.channel, c.status,
               COUNT(d.impression_id) AS impressions,
               COALESCE(SUM(d.clicks), 0) AS clicks,
               COALESCE(SUM(d.conversions), 0) AS conversions,
               COALESCE(SUM(d.cost_cents), 0) AS cost_cents
        FROM campaigns AS c
        JOIN dedup AS d ON d.campaign_id = c.campaign_id AND d.rn = 1
        GROUP BY c.campaign_id, c.advertiser_id, c.channel, c.status
        ORDER BY c.campaign_id
        """
    ).fetchall()

    metrics: list[dict[str, Any]] = []
    used_rows = 0
    for row in rows:
        impressions = int(row["impressions"])
        clicks = int(row["clicks"])
        conversions = int(row["conversions"])
        cost_cents = int(row["cost_cents"])
        used_rows += impressions
        ctr = round(clicks / impressions, 6)
        cpa_cents = round(cost_cents / conversions, 2) if conversions > 0 else None
        metrics.append(
            {
                "campaign_id": row["campaign_id"],
                "advertiser_id": row["advertiser_id"],
                "channel": row["channel"],
                "status": row["status"],
                "impressions": impressions,
                "clicks": clicks,
                "conversions": conversions,
                "cost_cents": cost_cents,
                "ctr": ctr,
                "cpa_cents": cpa_cents,
            }
        )

    diagnostics = {
        "total_rows": int(total_rows),
        "used_rows": int(used_rows),
        "skipped_rows": int(total_rows - used_rows),
        "duplicate_impression_ids": duplicate_impression_ids,
        "missing_campaign_ids": missing_campaign_ids,
        "skipped_duplicates": int(duplicate_extra_rows),
        "skipped_missing_fk_rows": int(orphan_rows),
    }
    return metrics, diagnostics


def _median_of(values: list[Any]) -> Any:
    non_null = [v for v in values if v is not None]
    if not non_null:
        return None
    return median(non_null)


def _merge_rounds(snapshots: list[list[dict[str, Any]]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for snapshot in snapshots:
        for metric in snapshot:
            grouped.setdefault(metric["campaign_id"], []).append(metric)
    merged: list[dict[str, Any]] = []
    for campaign_id in sorted(grouped):
        series = grouped[campaign_id]
        record = {
            "campaign_id": campaign_id,
            "advertiser_id": series[0]["advertiser_id"],
            "channel": series[0]["channel"],
            "status": series[0]["status"],
        }
        for key in METRIC_KEYS:
            record[key] = _median_of([item[key] for item in series])
        merged.append(record)
    return merged


def run_pipeline(
    db_path: str | os.PathLike[str],
    rounds: int | None = None,
    now: Any = None,
    clock: Callable[[], float] | None = None,
) -> dict[str, Any]:
    """执行多轮聚合并落库；返回聚合结果、诊断与延迟统计。"""
    if rounds is None:
        rounds = resolve_default_rounds()
    if isinstance(rounds, bool) or not isinstance(rounds, int) or rounds < 1:
        raise ValueError(f"rounds must be a positive integer, got {rounds!r}")
    tick = clock if clock is not None else time.perf_counter

    started_at = _iso_now(now)
    conn = _connect(db_path)
    try:
        snapshots: list[list[dict[str, Any]]] = []
        latencies_ms: list[float] = []
        first_diagnostics: dict[str, Any] | None = None
        for _ in range(rounds):
            t0 = tick()
            metrics, diagnostics = aggregate_campaign_metrics(conn)
            elapsed_ms = (tick() - t0) * 1000.0
            latencies_ms.append(max(float(elapsed_ms), 0.0))
            snapshots.append(metrics)
            if first_diagnostics is None:
                first_diagnostics = diagnostics
        finished_at = _iso_now(now)

        merged = _merge_rounds(snapshots)
        if first_diagnostics is None:
            raise PipelineError("no rounds executed")
        diagnostics = first_diagnostics
        p95_latency_ms = compute_p95(latencies_ms)
        total_impressions = sum(int(m["impressions"]) for m in merged)
        total_clicks = sum(int(m["clicks"]) for m in merged)
        total_conversions = sum(int(m["conversions"]) for m in merged)
        total_cost_cents = sum(int(m["cost_cents"]) for m in merged)

        logs: list[tuple[str, str]] = []
        for duplicate_id in diagnostics["duplicate_impression_ids"]:
            logs.append(("WARNING", f"skipped duplicate impression_id={duplicate_id}"))
        for missing_id in diagnostics["missing_campaign_ids"]:
            logs.append(("WARNING", f"skipped impressions with missing campaign_id={missing_id}"))
        logs.append(
            (
                "INFO",
                f"pipeline completed rounds={rounds} campaigns={len(merged)} "
                f"impressions={total_impressions}",
            )
        )

        with conn:
            cursor = conn.execute(
                """
                INSERT INTO pipeline_runs(
                    started_at, finished_at, rounds, campaign_count,
                    total_impressions, total_clicks, total_conversions, total_cost_cents,
                    p95_latency_ms, skipped_duplicates, skipped_missing_fk
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    started_at,
                    finished_at,
                    rounds,
                    len(merged),
                    total_impressions,
                    total_clicks,
                    total_conversions,
                    total_cost_cents,
                    p95_latency_ms,
                    diagnostics["skipped_duplicates"],
                    diagnostics["skipped_missing_fk_rows"],
                ),
            )
            run_id = int(cursor.lastrowid)
            conn.executemany(
                "INSERT INTO pipeline_logs(run_id, level, message, created_at) VALUES (?, ?, ?, ?)",
                [(run_id, level, message, finished_at) for level, message in logs],
            )
    finally:
        conn.close()

    return {
        "run_id": run_id,
        "rounds": rounds,
        "started_at": started_at,
        "finished_at": finished_at,
        "metrics": merged,
        "p95_latency_ms": p95_latency_ms,
        "latencies_ms": latencies_ms,
        "diagnostics": diagnostics,
        "logs_written": len(logs),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="广告投放数据管道聚合脚本")
    sub = parser.add_subparsers(dest="command", required=True)
    run_parser = sub.add_parser("run")
    run_parser.add_argument("--db", required=True)
    run_parser.add_argument("--rounds", type=int, default=None)
    args = parser.parse_args(argv)

    try:
        report = run_pipeline(args.db, rounds=args.rounds)
    except (ValueError, PipelineError, FileNotFoundError, sqlite3.Error) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
