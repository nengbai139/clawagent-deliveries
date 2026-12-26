"""性能与容量实测：每场景 7 轮，取中位数与 P95，统计错误率。

场景：
A 批量清分容量：500 笔待清分订单一次清分
B 重复结算请求：20 并发对同一清分记录发起结算（期望 1 成功 + 19 DuplicateSettlementError）
C 同账户并发清分：300 笔订单 / 6 worker 并发清分（期望无重复、无遗漏、0 错误）

用法：python3 scripts/bench_capacity.py
"""

from __future__ import annotations

import json
import math
import os
import statistics
import sys
import threading
import time
from pathlib import Path

import psycopg2
from psycopg2.extras import execute_values

PKG = Path(__file__).resolve().parent.parent
SRC = PKG / "solution" / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import clearing_service  # noqa: E402
import settlement_service  # noqa: E402
import txn_lock  # noqa: E402

DSN = os.environ.get("DATABASE_URL", "postgresql://clearing:clearing@127.0.0.1:55433/clearing")
os.environ["DATABASE_URL"] = DSN
ROUNDS = 7


def _reset(conn):
    with conn.cursor() as cur:
        cur.execute(
            "TRUNCATE TABLE reconciliation_alerts, settlement_records, "
            "clearing_records, orders, accounts RESTART IDENTITY CASCADE"
        )


def _seed(conn, account_id: str, count: int, amount: int = 100):
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO accounts (account_id, owner_name) VALUES (%s, %s)",
            (account_id, "虚构压测商户"),
        )
        execute_values(
            cur,
            "INSERT INTO orders (order_id, account_id, amount_cents) VALUES %s",
            [(f"{account_id}-ORD-{i:04d}", account_id, amount) for i in range(count)],
        )


def _stats(samples_ms: list[float]) -> dict:
    ordered = sorted(samples_ms)
    p95_index = max(0, math.ceil(0.95 * len(ordered)) - 1)
    return {
        "rounds": len(ordered),
        "median_ms": round(statistics.median(ordered), 2),
        "p95_ms": round(ordered[p95_index], 2),
        "min_ms": round(ordered[0], 2),
        "max_ms": round(ordered[-1], 2),
    }


def scenario_a(conn) -> dict:
    samples, errors = [], 0
    for _ in range(ROUNDS):
        _reset(conn)
        _seed(conn, "ACC-A", 500, 100)
        start = time.perf_counter()
        try:
            result = clearing_service.clear_pending_orders(batch_size=500)
            elapsed = (time.perf_counter() - start) * 1000
            assert result["orders_cleared"] == 500
            assert result["total_cents"] == 50000
            samples.append(elapsed)
        except Exception:
            errors += 1
    return {
        "name": "A_batch_clearing_500_orders",
        **_stats(samples),
        "total_requests": ROUNDS,
        "errors": errors,
        "error_rate": round(errors / ROUNDS, 4),
    }


def scenario_b(conn) -> dict:
    samples, total_errors, total_requests = [], 0, 0
    workers = 20
    for _ in range(ROUNDS):
        _reset(conn)
        _seed(conn, "ACC-B", 1, 12345)
        clearing_service.clear_pending_orders()
        with conn.cursor() as cur:
            cur.execute("SELECT clearing_id FROM clearing_records LIMIT 1")
            cid = cur.fetchone()[0]
        barrier = threading.Barrier(workers)
        outcomes: list[str] = []
        lock = threading.Lock()
        start = time.perf_counter()

        def worker(i: int) -> None:
            barrier.wait(timeout=10)
            try:
                settlement_service.settle_clearing(cid, f"bench-{i}")
                kind = "ok"
            except txn_lock.DuplicateSettlementError:
                kind = "duplicate"
            except Exception:
                kind = "error"
            with lock:
                outcomes.append(kind)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(workers)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)
        elapsed = (time.perf_counter() - start) * 1000
        samples.append(elapsed)
        total_requests += workers
        total_errors += outcomes.count("error")
        assert outcomes.count("ok") == 1, outcomes
        assert outcomes.count("duplicate") == workers - 1, outcomes
    return {
        "name": "B_concurrent_duplicate_settlement_20_threads",
        **_stats(samples),
        "total_requests": total_requests,
        "errors": total_errors,
        "error_rate": round(total_errors / total_requests, 4),
        "semantics": "per round: 1 ok + 19 DuplicateSettlementError",
    }


def scenario_c(conn) -> dict:
    samples, total_errors, workers = [], 0, 6
    for _ in range(ROUNDS):
        _reset(conn)
        _seed(conn, "ACC-C", 300, 100)
        barrier = threading.Barrier(workers)
        errors: list[str] = []
        lock = threading.Lock()
        start = time.perf_counter()

        def worker() -> None:
            barrier.wait(timeout=10)
            try:
                for _ in range(20):
                    result = clearing_service.clear_pending_orders(batch_size=50)
                    if result["orders_cleared"] == 0:
                        break
            except Exception as exc:  # noqa: BLE001
                with lock:
                    errors.append(repr(exc))

        threads = [threading.Thread(target=worker) for _ in range(workers)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)
        clearing_service.clear_pending_orders(batch_size=1000)
        elapsed = (time.perf_counter() - start) * 1000
        samples.append(elapsed)
        total_errors += len(errors)
        with conn.cursor() as cur:
            cur.execute("SELECT count(*), count(DISTINCT order_id), COALESCE(sum(amount_cents), 0) FROM clearing_records")
            count, distinct, total = cur.fetchone()
        assert (count, distinct, total) == (300, 300, 30000), (count, distinct, total)
    return {
        "name": "C_concurrent_clearing_same_account_300_orders_6_workers",
        **_stats(samples),
        "total_requests": ROUNDS * workers,
        "errors": total_errors,
        "error_rate": round(total_errors / (ROUNDS * workers), 4),
    }


def main() -> int:
    conn = psycopg2.connect(DSN)
    conn.autocommit = True
    try:
        results = [scenario_a(conn), scenario_b(conn), scenario_c(conn)]
    finally:
        conn.close()
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0 if all(r["errors"] == 0 for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
