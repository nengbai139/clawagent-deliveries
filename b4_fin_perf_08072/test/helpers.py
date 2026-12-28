"""测试公用：临时数据库、种子数据与并发执行器。"""

from __future__ import annotations

import os
import time
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Callable

import psycopg2
from psycopg2.extensions import parse_dsn


def solution_root() -> Path:
    default = Path(__file__).resolve().parents[1] / "workspace"
    return Path(os.environ.get("FIN_SOLUTION_ROOT", str(default))).resolve()


def admin_dsn() -> str:
    explicit = os.environ.get("FIN_DB_DSN")
    if explicit:
        return explicit
    host = os.environ.get("PGHOST", "127.0.0.1")
    port = os.environ.get("PGPORT", "5432")
    user = os.environ.get("PGUSER", "finance")
    password = os.environ.get("PGPASSWORD", "finance")
    dbname = os.environ.get("PGDATABASE", "postgres")
    return f"host={host} port={port} user={user} password={password} dbname={dbname}"


def dsn_for(dbname: str) -> str:
    params = parse_dsn(admin_dsn())
    params["dbname"] = dbname
    return " ".join(f"{key}={value}" for key, value in params.items())


def admin_connection():
    conn = psycopg2.connect(admin_dsn())
    conn.autocommit = True
    return conn


def create_database() -> tuple[str, str]:
    dbname = f"fin_grade_{uuid.uuid4().hex[:12]}"
    conn = admin_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(f'CREATE DATABASE "{dbname}"')
    finally:
        conn.close()
    return dbname, dsn_for(dbname)


def drop_database(dbname: str) -> None:
    conn = admin_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = %s AND pid <> pg_backend_pid()",
                (dbname,),
            )
            cur.execute(f'DROP DATABASE IF EXISTS "{dbname}"')
    finally:
        conn.close()


def migrate_solution(dsn: str) -> list[str]:
    import src.db as db

    conn = psycopg2.connect(dsn)
    try:
        return db.migrate_up(conn, solution_root() / "migrations")
    finally:
        conn.close()


def seed_accounts(dsn: str, balances: dict[str, int]) -> None:
    conn = psycopg2.connect(dsn)
    try:
        with conn.cursor() as cur:
            for account_id, balance_cents in balances.items():
                cur.execute(
                    "INSERT INTO accounts (account_id, name) VALUES (%s, %s) "
                    "ON CONFLICT (account_id) DO NOTHING",
                    (account_id, f"虚构账户-{account_id}"),
                )
                cur.execute(
                    """
                    INSERT INTO account_balances (account_id, balance_cents, version)
                    VALUES (%s, %s, 0)
                    ON CONFLICT (account_id) DO UPDATE
                       SET balance_cents = EXCLUDED.balance_cents, version = 0
                    """,
                    (account_id, balance_cents),
                )
        conn.commit()
    finally:
        conn.close()


def seed_bulk_ledger(dsn: str, rows: int) -> None:
    """生成完全虚构的账务流水：200 个账户、365 天、确定性公式。"""
    conn = psycopg2.connect(dsn)
    try:
        with conn.cursor() as cur:
            for i in range(1, 201):
                account_id = f"ACC-{i:04d}"
                cur.execute(
                    "INSERT INTO accounts (account_id, name) VALUES (%s, %s) "
                    "ON CONFLICT (account_id) DO NOTHING",
                    (account_id, f"虚构账户-{account_id}"),
                )
                cur.execute(
                    "INSERT INTO account_balances (account_id, balance_cents, version) "
                    "VALUES (%s, 0, 0) ON CONFLICT (account_id) DO NOTHING",
                    (account_id,),
                )
            cur.execute(
                """
                INSERT INTO ledger_entries (
                    batch_id, account_id, amount_cents, fee_cents,
                    direction, status, posted_at, idempotency_key
                )
                SELECT
                    'BATCH-' || lpad(((g - 1) %% 50 + 1)::text, 3, '0'),
                    'ACC-' || lpad((((g - 1) %% 200) + 1)::text, 4, '0'),
                    100 + (g %% 900),
                    (g %% 7) * 3,
                    CASE WHEN g %% 3 = 0 THEN 'debit' ELSE 'credit' END,
                    CASE WHEN g %% 50 = 0 THEN 'void' ELSE 'posted' END,
                    TIMESTAMPTZ '2026-01-01 00:00:00+00'
                        + ((g %% 365) * INTERVAL '1 day')
                        + ((g %% 1440) * INTERVAL '1 minute'),
                    'seed-' || g
                FROM generate_series(1, %s) AS g
                """,
                (rows,),
            )
        conn.commit()
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute("ANALYZE accounts")
            cur.execute("ANALYZE account_balances")
            cur.execute("ANALYZE ledger_entries")
    finally:
        conn.close()


def expected_daily_summary(
    conn, account_id: str, start_date: date, end_date: date
) -> list[tuple[date, int, int]]:
    """独立于被测实现的预期结果（直接聚合基表）。"""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT
                (posted_at AT TIME ZONE 'UTC')::date AS post_date,
                SUM(
                    CASE
                        WHEN direction = 'credit' THEN amount_cents - fee_cents
                        ELSE -(amount_cents - fee_cents)
                    END
                )::bigint AS net_cents,
                COUNT(*)::bigint AS entry_count
            FROM ledger_entries
            WHERE account_id = %s
              AND status = 'posted'
              AND posted_at >= ((%s::date)::timestamp AT TIME ZONE 'UTC')
              AND posted_at < (((%s::date) + 1)::timestamp AT TIME ZONE 'UTC')
            GROUP BY (posted_at AT TIME ZONE 'UTC')::date
            ORDER BY post_date
            """,
            (account_id, start_date, end_date),
        )
        return [(row[0], int(row[1]), int(row[2])) for row in cur.fetchall()]


def run_in_threads(
    dsn: str,
    workers: int,
    fn: Callable[[psycopg2.extensions.connection, int], object],
) -> tuple[list[object], list[BaseException], float]:
    """在 `workers` 条独立连接上并发执行 fn(conn, worker_index)。

    用 Barrier 确保所有工作线程同时起跑；返回 (结果列表, 异常列表, 耗时秒)。
    """
    import threading

    barrier = threading.Barrier(workers)
    results: list[object] = [None] * workers
    errors: list[BaseException] = []

    def runner(index: int) -> None:
        conn = psycopg2.connect(dsn)
        try:
            barrier.wait(timeout=10)
            results[index] = fn(conn, index)
        except BaseException as exc:  # noqa: BLE001 - 测试需要收集全部异常
            try:
                conn.rollback()
            except Exception:
                pass
            errors.append(exc)
        finally:
            try:
                conn.close()
            except Exception:
                pass

    threads = [threading.Thread(target=runner, args=(i,)) for i in range(workers)]
    started = time.perf_counter()
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    elapsed = time.perf_counter() - started
    alive = [t for t in threads if t.is_alive()]
    if alive:
        raise TimeoutError(f"{len(alive)} worker threads did not finish in 60s")
    return results, errors, elapsed


def p95(samples: list[float]) -> float:
    ordered = sorted(samples)
    if not ordered:
        raise ValueError("no latency samples")
    index = max(0, min(len(ordered) - 1, -(-len(ordered) * 95 // 100) - 1))
    return ordered[index]


def utc(year: int, month: int, day: int) -> datetime:
    return datetime(year, month, day, tzinfo=timezone.utc)