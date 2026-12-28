#!/usr/bin/env python3
"""实测对比：workspace（初始缺陷） vs reference_solution（参考解）的关键指标。

用法：
  export FIN_DB_DSN="host=127.0.0.1 port=5432 user=finance password=finance dbname=postgres"
  python scripts/bench_evidence.py

输出 JSON：日汇总 P95、并发读 P95、EXPLAIN 计划、丢失更新、缓存旧值等。
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "test"))

import config  # noqa: E402
import helpers  # noqa: E402


def _prepare(target: str):
    tmp = Path(tempfile.mkdtemp(prefix=f"fin_bench_{target}_"))
    sol = tmp / "solution"
    shutil.copytree(ROOT / "workspace", sol)
    if target == "reference_solution":
        shutil.copytree(ROOT / "reference_solution", sol, dirs_exist_ok=True)
    for name in list(sys.modules):
        if name == "src" or name.startswith("src."):
            del sys.modules[name]
    sys.path.insert(0, str(sol))
    os.environ["FIN_SOLUTION_ROOT"] = str(sol)
    return tmp, sol


def _cleanup(tmp: Path, sol: Path, dbname: str):
    helpers.drop_database(dbname)
    if str(sol) in sys.path:
        sys.path.remove(str(sol))
    shutil.rmtree(tmp, ignore_errors=True)


def _measure(target: str) -> dict:
    import psycopg2

    tmp, sol = _prepare(target)
    dbname, dsn = helpers.create_database()
    try:
        migrated = helpers.migrate_solution(dsn)
        seed_started = time.perf_counter()
        helpers.seed_bulk_ledger(dsn, config.seed_rows())
        seed_seconds = round(time.perf_counter() - seed_started, 2)

        import src.balance_service as balance_service
        import src.cache as cache_mod
        import src.ledger_service as ledger_service

        start, end_short, end_wide = date(2026, 1, 1), date(2026, 2, 28), date(2026, 12, 31)

        def summary_samples(conn, account_id, start_date, end_date, rounds):
            ledger_service.get_daily_summary(conn, account_id, start_date, end_date)
            samples = []
            for _ in range(rounds):
                t0 = time.perf_counter()
                rows = ledger_service.get_daily_summary(conn, account_id, start_date, end_date)
                samples.append((time.perf_counter() - t0) * 1000.0)
            return rows, samples

        conn = psycopg2.connect(dsn)
        try:
            rows_short, single_samples = summary_samples(
                conn, "ACC-0007", start, end_short, config.query_rounds()
            )
            rows_wide, wide_samples = summary_samples(
                conn, "ACC-0123", start, end_wide, config.query_rounds()
            )
            with conn.cursor() as cur:
                cur.execute(
                    "EXPLAIN (FORMAT JSON) " + ledger_service.SUMMARY_SQL,
                    ("ACC-0007", start, end_short),
                )
                plan_doc = cur.fetchone()[0]
            if isinstance(plan_doc, str):
                plan_doc = json.loads(plan_doc)
            node_types, index_names, relations = [], [], []
            def walk(node):
                node_types.append(node.get("Node Type", ""))
                if "Index Name" in node:
                    index_names.append(node["Index Name"])
                if "Relation Name" in node:
                    relations.append((node.get("Node Type", ""), node["Relation Name"]))
                for child in node.get("Plans", []) or []:
                    walk(child)
            for plan in plan_doc:
                walk(plan["Plan"])
            cached = cache_mod.BalanceCache()
            balance_service.get_balance_cached(conn, "ACC-0007", cache=cached)
            balance_service.update_balance(conn, "ACC-0007", 12345, cache=cached)
            cache_after_update = balance_service.get_balance_cached(conn, "ACC-0007", cache=cached)
            db_balance_after_update = balance_service.get_balance(conn, "ACC-0007").balance_cents
        finally:
            conn.close()

        # 10 并发读者 P95
        def reader(conn, _idx):
            samples = []
            for _ in range(5):
                t0 = time.perf_counter()
                rows = ledger_service.get_daily_summary(conn, "ACC-0007", start, end_short)
                samples.append((time.perf_counter() - t0) * 1000.0)
            return len(rows), samples

        reader_results, reader_errors, _ = helpers.run_in_threads(
            dsn, config.concurrency(), reader
        )
        concurrent_samples = [
            sample for _count, samples in reader_results for sample in samples
        ]

        # 并发入账（丢失更新验证）
        helpers.seed_accounts(dsn, {"ACC-LOST": 0})
        workers = config.concurrency()
        def depositor(conn, _idx):
            for _ in range(5):
                balance_service.update_balance(conn, "ACC-LOST", 100)
            return "ok"
        _, deposit_errors, _ = helpers.run_in_threads(dsn, workers, depositor)
        conn = psycopg2.connect(dsn)
        try:
            final_lost = balance_service.get_balance(conn, "ACC-LOST").balance_cents
        finally:
            conn.close()

        return {
            "target": target,
            "seed_rows": config.seed_rows(),
            "p95_threshold_ms": config.p95_threshold_ms(),
            "concurrent_p95_threshold_ms": config.concurrent_p95_threshold_ms(),
            "migrations_applied": migrated,
            "seed_seconds": seed_seconds,
            "summary_single_p95_ms": round(helpers.p95(single_samples), 2),
            "summary_wide_p95_ms": round(helpers.p95(wide_samples), 2),
            "summary_concurrent_p95_ms": round(helpers.p95(concurrent_samples), 2),
            "reader_errors": len(reader_errors),
            "plan_node_types": node_types,
            "plan_index_names": index_names,
            "plan_seq_scan_ledger": any(
                ntype == "Seq Scan" and rel == "ledger_entries"
                for ntype, rel in relations
            ),
            "summary_rows_short": len(rows_short),
            "summary_rows_wide": len(rows_wide),
            "cache_value_after_update": cache_after_update,
            "db_value_after_update": db_balance_after_update,
            "concurrent_expected_balance": workers * 5 * 100,
            "concurrent_actual_balance": final_lost,
            "concurrent_errors": len(deposit_errors),
        }
    finally:
        _cleanup(tmp, sol, dbname)


def main() -> int:
    os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    if not os.environ.get("FIN_DB_DSN"):
        print(
            "FIN_DB_DSN is required, e.g. export FIN_DB_DSN='host=127.0.0.1 port=5432 user=finance password=finance dbname=postgres'",
            file=sys.stderr,
        )
        return 2
    results = [_measure("workspace"), _measure("reference_solution")]
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())