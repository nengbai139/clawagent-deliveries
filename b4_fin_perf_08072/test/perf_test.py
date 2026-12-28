"""性能与容量判分测试（4 项）：P95 延迟、查询计划索引命中、并发读容量。"""

from __future__ import annotations

import json
import time
from datetime import date

import psycopg2

import config
from helpers import expected_daily_summary, p95, run_in_threads

TARGET_ACCOUNT = "ACC-0007"
WIDE_ACCOUNT = "ACC-0123"
START = date(2026, 1, 1)
END_SHORT = date(2026, 2, 28)
END_WIDE = date(2026, 12, 31)


def _measure_summary(dsn: str, account_id: str, start: date, end: date):
    import src.ledger_service as ledger_service

    conn = psycopg2.connect(dsn)
    try:
        # 1 次预热（连接/计划缓存冷启动），随后 10 轮计时取 P95。
        ledger_service.get_daily_summary(conn, account_id, start, end)
        samples_ms: list[float] = []
        last_rows = None
        for _ in range(config.query_rounds()):
            began = time.perf_counter()
            last_rows = ledger_service.get_daily_summary(conn, account_id, start, end)
            samples_ms.append((time.perf_counter() - began) * 1000.0)
        return last_rows, samples_ms
    finally:
        conn.close()


def test_perf_p95_summary_query_within_sla(seeded_db):
    dsn = seeded_db["dsn"]
    rows, samples = _measure_summary(dsn, TARGET_ACCOUNT, START, END_SHORT)
    measured_p95 = p95(samples)
    assert measured_p95 <= config.p95_threshold_ms(), (
        f"p95={measured_p95:.1f}ms exceeds {config.p95_threshold_ms():.1f}ms; "
        f"samples={[round(s, 1) for s in samples]}"
    )

    conn = psycopg2.connect(dsn)
    try:
        expected = expected_daily_summary(conn, TARGET_ACCOUNT, START, END_SHORT)
    finally:
        conn.close()
    actual = [(row.post_date, row.net_cents, row.entry_count) for row in rows]
    assert actual == expected


def test_perf_query_plan_uses_ledger_index(seeded_db):
    import src.ledger_service as ledger_service

    conn = psycopg2.connect(seeded_db["dsn"])
    try:
        with conn.cursor() as cur:
            cur.execute(
                "EXPLAIN (FORMAT JSON) " + ledger_service.SUMMARY_SQL,
                (TARGET_ACCOUNT, START, END_SHORT),
            )
            plan_doc = cur.fetchone()[0]
    finally:
        conn.close()
    if isinstance(plan_doc, str):
        plan_doc = json.loads(plan_doc)

    node_types: list[str] = []
    index_names: list[str] = []
    scan_relations: list[tuple[str, str]] = []

    def walk(node: dict) -> None:
        node_type = node.get("Node Type", "")
        node_types.append(node_type)
        if "Index Name" in node:
            index_names.append(node["Index Name"])
        if "Relation Name" in node:
            scan_relations.append((node_type, node["Relation Name"]))
        for child in node.get("Plans", []) or []:
            walk(child)

    for plan in plan_doc:
        walk(plan["Plan"])

    seq_scan_ledger = [
        relation
        for node_type, relation in scan_relations
        if node_type == "Seq Scan" and relation == "ledger_entries"
    ]
    assert not seq_scan_ledger, f"unexpected full scan plan: {node_types}"
    assert config.index_name() in index_names, (
        f"expected index {config.index_name()}, got {index_names}"
    )


def test_perf_p95_summary_under_concurrent_readers(seeded_db):
    import src.ledger_service as ledger_service

    dsn = seeded_db["dsn"]
    workers = config.concurrency()

    def worker(conn, _index):
        samples: list[float] = []
        counts: list[int] = []
        for _ in range(5):
            began = time.perf_counter()
            rows = ledger_service.get_daily_summary(
                conn, TARGET_ACCOUNT, START, END_SHORT
            )
            samples.append((time.perf_counter() - began) * 1000.0)
            counts.append(len(rows))
        return counts, samples

    results, errors, _ = run_in_threads(dsn, workers, worker)
    assert errors == []
    all_samples = [sample for _counts, samples in results for sample in samples]
    measured_p95 = p95(all_samples)
    assert measured_p95 <= config.concurrent_p95_threshold_ms(), (
        f"concurrent p95={measured_p95:.1f}ms exceeds "
        f"{config.concurrent_p95_threshold_ms():.1f}ms"
    )
    expected_counts = results[0][0]
    assert all(counts == expected_counts for counts, _samples in results)
    assert all(count > 0 for count in expected_counts)


def test_perf_p95_wide_date_range_matches_totals(seeded_db):
    dsn = seeded_db["dsn"]
    rows, samples = _measure_summary(dsn, WIDE_ACCOUNT, START, END_WIDE)
    measured_p95 = p95(samples)
    assert measured_p95 <= config.p95_threshold_ms(), (
        f"wide-range p95={measured_p95:.1f}ms exceeds {config.p95_threshold_ms():.1f}ms"
    )

    conn = psycopg2.connect(dsn)
    try:
        expected = expected_daily_summary(conn, WIDE_ACCOUNT, START, END_WIDE)
    finally:
        conn.close()
    actual = [(row.post_date, row.net_cents, row.entry_count) for row in rows]
    assert actual == expected
    assert sum(entry_count for _day, _net, entry_count in actual) > 0