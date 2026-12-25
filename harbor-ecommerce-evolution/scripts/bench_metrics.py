"""Emit measured concurrency / latency metrics used in the delivery evidence."""
from __future__ import annotations

import json
import os
import pathlib
import sys
import tempfile
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

TASK_ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(TASK_ROOT) not in sys.path:
    sys.path.insert(0, str(TASK_ROOT))

import psycopg2  # noqa: E402

from seed import seed_database  # noqa: E402
from solution import inventory  # noqa: E402
from solution.app import create_order  # noqa: E402
from solution.config import Config  # noqa: E402
from tools import migrate  # noqa: E402

BASE_DSN = os.environ.get("ECOM_DATABASE_URL") or "postgresql://harbor:harbor@127.0.0.1:55432/harbor_test"


def _dsn_for(schema: str) -> str:
    separator = "&" if "?" in BASE_DSN else "?"
    return f"{BASE_DSN}{separator}options=-c%20search_path%3D{schema}"


def main() -> int:
    cfg = Config.from_env()
    schema = "bench_" + uuid.uuid4().hex[:12]
    admin = psycopg2.connect(BASE_DSN)
    admin.autocommit = True
    with admin.cursor() as cur:
        cur.execute(f'CREATE SCHEMA "{schema}"')
    try:
        dsn = _dsn_for(schema)
        migrate.migrate_up(dsn)
        seed_database(dsn)

        def execute(sql: str, params: tuple = ()) -> None:
            conn = psycopg2.connect(dsn)
            try:
                with conn.cursor() as cur:
                    cur.execute(sql, params)
                conn.commit()
            finally:
                conn.close()

        # 1) 20 concurrent decrements against stock 10.
        execute("UPDATE inventory SET on_hand = %s WHERE product_id = %s", (10, 2001))
        successes: list[int] = []
        insufficient = 0
        unexpected: list[str] = []

        def reserve_worker(_: int) -> int:
            return inventory.reserve(dsn, 2001, 1, config=cfg)

        with ThreadPoolExecutor(max_workers=20) as pool:
            futures = [pool.submit(reserve_worker, i) for i in range(20)]
            for future in futures:
                try:
                    successes.append(future.result())
                except inventory.InsufficientStock:
                    insufficient += 1
                except Exception as exc:  # pragma: no cover
                    unexpected.append(repr(exc))

        # 2) 50 write-interface calls, 10 concurrent workers, P95 = 48th of 50 ascending.
        conn = psycopg2.connect(dsn)
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT on_hand FROM inventory WHERE product_id = %s", (2001,))
                final_stock_after_decrements = int(cur.fetchone()[0])
        finally:
            conn.close()
        execute("UPDATE inventory SET on_hand = %s WHERE product_id = %s", (50, 2002))
        user_ids = list(range(9000, 9050))
        for user_id in user_ids:
            execute(
                "INSERT INTO users (id, email, display_name, membership_seq) VALUES (%s, %s, %s, 0)",
                (user_id, f"bench-{user_id}@example.test", f"Bench {user_id}"),
            )
        durations_ms: list[float] = []
        write_errors: list[str] = []

        def write_worker(user_id: int):
            started = time.perf_counter()
            try:
                result = create_order(dsn, user_id, 2002, 1, config=cfg)
            except Exception as exc:  # pragma: no cover
                return None, repr(exc), (time.perf_counter() - started) * 1000
            return result, None, (time.perf_counter() - started) * 1000

        with ThreadPoolExecutor(max_workers=10) as pool:
            for result, error, elapsed in pool.map(write_worker, user_ids):
                durations_ms.append(elapsed)
                if error is not None:
                    write_errors.append(error)

        ordered = sorted(durations_ms)
        p95 = cfg.p95(durations_ms)
        metrics = {
            "config": {
                "p95_sample_size": cfg.p95_sample_size,
                "p95_rank": cfg.p95_rank,
                "p95_max_ms": cfg.p95_max_ms,
                "max_error_rate": cfg.max_error_rate,
                "min_correctness": cfg.min_correctness,
            },
            "concurrent_decrements": {
                "total": 20,
                "successes": len(successes),
                "insufficient_stock": insufficient,
                "unexpected_errors": len(unexpected),
                "error_rate": len(unexpected) / 20,
                "correctness": (len(successes) + insufficient) / 20,
                "final_stock": final_stock_after_decrements,
            },
            "write_latency_50": {
                "total": len(durations_ms),
                "successes": len(durations_ms) - len(write_errors),
                "unexpected_errors": len(write_errors),
                "error_rate": len(write_errors) / len(durations_ms),
                "correctness": 1.0 - len(write_errors) / len(durations_ms),
                "min_ms": round(ordered[0], 3),
                "median_ms": round(ordered[24], 3),
                "rank48_ms": round(ordered[47], 3),
                "p95_ms": round(p95, 3),
                "max_ms": round(ordered[-1], 3),
                "within_limit": p95 <= cfg.p95_max_ms,
            },
        }
        print(json.dumps(metrics, ensure_ascii=False, indent=2))
    finally:
        with admin.cursor() as cur:
            cur.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        admin.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
