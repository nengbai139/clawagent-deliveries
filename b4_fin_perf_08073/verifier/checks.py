#!/usr/bin/env python3
"""财务中台 · 性能与容量工程 · 判分检查实现。

每个检查在独立子进程中执行（`verifier/checks.py --worker <name>`），避免
workspace / reference_solution / 变异体的同名模块在同一个进程里互相污染。

检查项：
  migration    空库 V1/V2 up -> down -> up；V2 联合索引存在且 down 后消失
  concurrency  10 并发 × 10 轮同账户过账；错误率 <= 0.2%、余额不丢失、
               重复凭证抛 PostingConflict 且整单回滚、借贷方向与批量过账正确
  perf         seed 4 万条流水；最近流水查询走 (account_no, period, created_at)
               联合索引，10 轮 P95 <= 阈值
  cache        余额缓存预热后过账并提交，下一次读取必须看到新余额（提交后失效）

阈值与连接串均通过环境变量覆盖，回滚值即代码中的默认值：
  B4FIN_DATABASE_URL / B4FIN_SQLITE_PATH
  B4FIN_ERROR_RATE_THRESHOLD / B4FIN_CONCURRENCY_P95_LIMIT_MS
  B4FIN_CONCURRENCY_WORKERS / B4FIN_CONCURRENCY_ROUNDS
  B4FIN_PERF_P95_LIMIT_MS / B4FIN_PERF_RUNS / B4FIN_PERF_SEED_ROWS / B4FIN_PERF_ACCOUNTS
  B4FIN_MUTATION_MIN_KILL_RATE
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import uuid
from functools import lru_cache
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATABASE_URL = "postgresql://finlab:finlab@127.0.0.1:55436/fin_perf"

ERROR_RATE_THRESHOLD = float(os.environ.get("B4FIN_ERROR_RATE_THRESHOLD", "0.002"))
CONCURRENCY_P95_LIMIT_MS = float(
    os.environ.get("B4FIN_CONCURRENCY_P95_LIMIT_MS", "2000.0")
)
CONCURRENCY_WORKERS = int(os.environ.get("B4FIN_CONCURRENCY_WORKERS", "10"))
CONCURRENCY_ROUNDS = int(os.environ.get("B4FIN_CONCURRENCY_ROUNDS", "10"))
PERF_P95_LIMIT_MS = float(os.environ.get("B4FIN_PERF_P95_LIMIT_MS", "5.0"))
PERF_RUNS = int(os.environ.get("B4FIN_PERF_RUNS", "10"))
PERF_WARMUPS = int(os.environ.get("B4FIN_PERF_WARMUPS", "2"))
PERF_SEED_ROWS = int(os.environ.get("B4FIN_PERF_SEED_ROWS", "120000"))
PERF_ACCOUNTS = int(os.environ.get("B4FIN_PERF_ACCOUNTS", "200"))
MUTATION_MIN_KILL_RATE = float(os.environ.get("B4FIN_MUTATION_MIN_KILL_RATE", "0.80"))

CHECK_SEQUENCE = ("migration", "concurrency", "perf", "cache")
REQUIRED_TABLES = ("ledger_entry", "account_balance")
CONCURRENCY_ACCOUNT = "ACC-CONC-0001"
CONCURRENCY_PERIOD = "2026-11"
CONCURRENCY_AMOUNT_CENTS = 100
CACHE_ACCOUNT = "ACC-CACHE-0001"
CACHE_PERIOD = "2026-11"
PERF_PERIOD = "2026-11"

RECENT_ENTRIES_QUERY = (
    "SELECT entry_id, voucher_no, account_no, period, amount_cents, "
    "direction, created_at FROM ledger_entry "
    "WHERE account_no = %s AND period = %s "
    "ORDER BY created_at DESC, entry_id DESC LIMIT %s"
)

RESULT_MARKER = "__B4FIN_RESULT__"


# ---------------------------------------------------------------------------
# 迁移脚本解析
# ---------------------------------------------------------------------------
def _migration_section(text: str, direction: str) -> str:
    marker = re.compile(
        rf"^\s*--\s*migrate:{direction}\s*$", re.IGNORECASE | re.MULTILINE
    )
    match = marker.search(text)
    if match is None:
        return ""
    rest = text[match.end():]
    next_marker = re.search(
        r"^\s*--\s*migrate:(up|down)\s*$", rest, re.IGNORECASE | re.MULTILINE
    )
    return rest[: next_marker.start()] if next_marker else rest


def _split_statements(sql: str) -> list[str]:
    statements = []
    for raw in sql.split(";"):
        stmt = raw.strip()
        if not stmt:
            continue
        lines = [ln for ln in stmt.splitlines() if not ln.strip().startswith("--")]
        if not "".join(lines).strip():
            continue
        statements.append(stmt)
    return statements


def _translate_sqlite_ddl(sql: str) -> str:
    return re.sub(
        r"\bBIGSERIAL\s+PRIMARY\s+KEY\b",
        "INTEGER PRIMARY KEY AUTOINCREMENT",
        sql,
        flags=re.IGNORECASE,
    )


# ---------------------------------------------------------------------------
# 数据库供给：PostgreSQL 独立 schema（优先）或 SQLite 临时文件（回退）
# ---------------------------------------------------------------------------
class Provision:
    def __init__(self, db_url: str | None, label: str):
        self.requested_url = db_url or os.environ.get("B4FIN_DATABASE_URL", DEFAULT_DATABASE_URL)
        self.label = label
        self.dialect = ""
        self.schema: str | None = None
        self.sqlite_path: str | None = None
        self.fallback_from: str | None = None
        self.env_url = ""
        self._cleanup_sqlite = False
        self._old_env = {
            "B4FIN_DATABASE_URL": os.environ.get("B4FIN_DATABASE_URL"),
            "B4FIN_SQLITE_PATH": os.environ.get("B4FIN_SQLITE_PATH"),
        }

        if self.requested_url.startswith("sqlite://"):
            self._setup_sqlite(self.requested_url[len("sqlite://"):], label)
        else:
            try:
                import psycopg2

                admin = psycopg2.connect(self.requested_url, connect_timeout=3)
                admin.autocommit = True
                schema = f"b4fin_{label}_{uuid.uuid4().hex[:8]}"
                with admin.cursor() as cur:
                    cur.execute(f'CREATE SCHEMA "{schema}"')
                admin.close()
                self.dialect = "postgresql"
                self.schema = schema
                sep = "&" if "?" in self.requested_url else "?"
                self.env_url = (
                    f"{self.requested_url}{sep}options=-csearch_path%3D{schema}"
                )
            except Exception as exc:
                self.fallback_from = f"{self.requested_url} ({type(exc).__name__}: {exc})"
                self._setup_sqlite("", label)

        os.environ["B4FIN_DATABASE_URL"] = self.env_url
        if self.dialect == "sqlite" and self.sqlite_path:
            os.environ["B4FIN_SQLITE_PATH"] = self.sqlite_path

    def _setup_sqlite(self, raw_path: str, label: str) -> None:
        if not raw_path or raw_path == ":memory:":
            fd, path = tempfile.mkstemp(prefix=f"b4fin_{label}_", suffix=".sqlite")
            os.close(fd)
            os.unlink(path)
            self._cleanup_sqlite = True
        else:
            p = Path(raw_path)
            p.parent.mkdir(parents=True, exist_ok=True)
            if p.exists():
                p.unlink()
            path = str(p)
        self.dialect = "sqlite"
        self.sqlite_path = path
        self.env_url = f"sqlite://{path}"

    def cleanup(self) -> None:
        if self.dialect == "postgresql" and self.schema:
            try:
                import psycopg2

                admin = psycopg2.connect(self.requested_url, connect_timeout=3)
                admin.autocommit = True
                with admin.cursor() as cur:
                    cur.execute(f'DROP SCHEMA IF EXISTS "{self.schema}" CASCADE')
                admin.close()
            except Exception:
                pass
        if self.dialect == "sqlite" and self._cleanup_sqlite and self.sqlite_path:
            try:
                os.unlink(self.sqlite_path)
            except OSError:
                pass
        for key, value in self._old_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def _raw_connect(provision: Provision):
    if provision.dialect == "postgresql":
        import psycopg2

        conn = psycopg2.connect(provision.env_url, connect_timeout=5)
        conn.autocommit = True
        return conn
    conn = sqlite3.connect(provision.sqlite_path, timeout=15.0, isolation_level=None)
    conn.execute("PRAGMA busy_timeout = 15000")
    return conn


def _exec_sql(conn, dialect: str, sql: str) -> None:
    if dialect == "sqlite":
        sql = _translate_sqlite_ddl(sql)
    cur = conn.cursor()
    try:
        cur.execute(sql)
    finally:
        cur.close()


def _apply_migrations(conn, dialect: str, migrations_dir: Path, direction: str, steps: list[str]) -> None:
    files = sorted(migrations_dir.glob("V*.sql"))
    if direction == "down":
        files = list(reversed(files))
    for path in files:
        sql = _migration_section(path.read_text(encoding="utf-8"), direction)
        statements = _split_statements(sql)
        if not statements:
            raise RuntimeError(f"{path.name} 缺少 -- migrate:{direction} 或语句为空")
        for stmt in statements:
            _exec_sql(conn, dialect, stmt)
        steps.append(f"{path.name}:{direction}")


def _table_names(conn, dialect: str) -> list[str]:
    cur = conn.cursor()
    try:
        if dialect == "postgresql":
            cur.execute(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = current_schema() AND table_type = 'BASE TABLE' "
                "ORDER BY table_name"
            )
        else:
            cur.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' "
                "AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        return [row[0] for row in cur.fetchall()]
    finally:
        cur.close()


def _parse_index_columns(definition: str) -> list[str]:
    match = re.search(r"USING\s+\w+\s*\((.+)\)\s*$", definition)
    if match is None:
        match = re.search(r"\((.*)\)", definition)
    if match is None:
        return []
    columns = []
    depth = 0
    current = []
    for ch in match.group(1):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            columns.append("".join(current).strip())
            current = []
        else:
            current.append(ch)
    if "".join(current).strip():
        columns.append("".join(current).strip())
    parsed = []
    for part in columns:
        token = part.split()[0].strip('"')
        parsed.append(token)
    return parsed


def _indexes(conn, dialect: str, table: str) -> list[dict]:
    cur = conn.cursor()
    result: list[dict] = []
    try:
        if dialect == "postgresql":
            cur.execute(
                "SELECT ic.relname, pg_get_indexdef(i.indexrelid) "
                "FROM pg_index i "
                "JOIN pg_class ic ON ic.oid = i.indexrelid "
                "JOIN pg_class tc ON tc.oid = i.indrelid "
                "JOIN pg_namespace n ON n.oid = tc.relnamespace "
                "WHERE n.nspname = current_schema() AND tc.relname = %s "
                "ORDER BY ic.relname",
                (table,),
            )
            for name, definition in cur.fetchall():
                result.append(
                    {
                        "name": name,
                        "columns": _parse_index_columns(definition),
                        "definition": definition,
                    }
                )
        else:
            cur.execute(f"PRAGMA index_list({table})")
            rows = cur.fetchall()
            for row in rows:
                name = row[1]
                cur2 = conn.cursor()
                try:
                    cur2.execute(f"PRAGMA index_info({name})")
                    cols = [r[2] for r in cur2.fetchall()]
                finally:
                    cur2.close()
                result.append({"name": name, "columns": cols, "definition": ""})
    finally:
        cur.close()
    return result


def _composite_indexes(conn, dialect: str, table: str = "ledger_entry") -> list[dict]:
    return [
        idx
        for idx in _indexes(conn, dialect, table)
        if idx["columns"][:3] == ["account_no", "period", "created_at"]
    ]


def _nearest_rank_p95(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, math.ceil(0.95 * len(ordered)) - 1)
    return ordered[index]


def _load_candidate_modules(src_dir: Path):
    src = str(Path(src_dir).resolve())
    if src in sys.path:
        sys.path.remove(src)
    sys.path.insert(0, src)
    import cache as candidate_cache
    import balance_service as candidate_balance
    import db as candidate_db
    import ledger_service as candidate_ledger

    return {
        "cache": candidate_cache,
        "balance": candidate_balance,
        "db": candidate_db,
        "ledger": candidate_ledger,
    }


# ---------------------------------------------------------------------------
# Worker：migration
# ---------------------------------------------------------------------------
def _worker_migration(candidate_dir: Path, db_url: str | None) -> dict:
    migrations_dir = candidate_dir / "migrations"
    expected_files = ["V1__init.sql", "V2__add_balance_index.sql"]
    actual_files = sorted(p.name for p in migrations_dir.glob("V*.sql"))
    provision = Provision(db_url, "migration")
    try:
        conn = _raw_connect(provision)
        steps: list[str] = []
        try:
            _apply_migrations(conn, provision.dialect, migrations_dir, "up", steps)
            tables_first_up = _table_names(conn, provision.dialect)
            composite_first_up = _composite_indexes(conn, provision.dialect)

            v2_path = migrations_dir / "V2__add_balance_index.sql"
            if v2_path.exists():
                down_sql = _migration_section(v2_path.read_text(encoding="utf-8"), "down")
                for stmt in _split_statements(down_sql):
                    _exec_sql(conn, provision.dialect, stmt)
                steps.append("V2__add_balance_index.sql:down")
            composite_after_v2_down = _composite_indexes(conn, provision.dialect)
            tables_after_v2_down = _table_names(conn, provision.dialect)

            v1_path = migrations_dir / "V1__init.sql"
            if v1_path.exists():
                down_sql = _migration_section(v1_path.read_text(encoding="utf-8"), "down")
                for stmt in _split_statements(down_sql):
                    _exec_sql(conn, provision.dialect, stmt)
                steps.append("V1__init.sql:down")
            tables_after_down = _table_names(conn, provision.dialect)

            _apply_migrations(conn, provision.dialect, migrations_dir, "up", steps)
            tables_second_up = _table_names(conn, provision.dialect)
            composite_second_up = _composite_indexes(conn, provision.dialect)
        finally:
            conn.close()

        expected_steps = [
            "V1__init.sql:up",
            "V2__add_balance_index.sql:up",
            "V2__add_balance_index.sql:down",
            "V1__init.sql:down",
            "V1__init.sql:up",
            "V2__add_balance_index.sql:up",
        ]
        required = set(REQUIRED_TABLES)
        passed = (
            actual_files == expected_files
            and steps == expected_steps
            and required.issubset(set(tables_first_up))
            and required.issubset(set(tables_after_v2_down))
            and tables_after_down == []
            and required.issubset(set(tables_second_up))
            and len(composite_first_up) >= 1
            and len(composite_second_up) >= 1
            and len(composite_after_v2_down) == 0
        )
        return {
            "passed": passed,
            "detail": {
                "dialect": provision.dialect,
                "fallback_from": provision.fallback_from,
                "migration_files": actual_files,
                "steps": steps,
                "expected_steps": expected_steps,
                "tables_after_first_up": tables_first_up,
                "tables_after_v2_down": tables_after_v2_down,
                "tables_after_down": tables_after_down,
                "tables_after_second_up": tables_second_up,
                "composite_indexes_first_up": composite_first_up,
                "composite_indexes_after_v2_down": composite_after_v2_down,
                "composite_indexes_second_up": composite_second_up,
                "up_down_up": steps == expected_steps,
            },
        }
    finally:
        provision.cleanup()


# ---------------------------------------------------------------------------
# Worker：concurrency（含唯一约束回滚 / 借贷方向 / 批量聚合）
# ---------------------------------------------------------------------------
def _worker_concurrency(candidate_dir: Path, db_url: str | None) -> dict:
    provision = Provision(db_url, "concurrency")
    try:
        raw = _raw_connect(provision)
        try:
            _apply_migrations(
                raw, provision.dialect, candidate_dir / "migrations", "up", []
            )
        finally:
            raw.close()

        modules = _load_candidate_modules(candidate_dir / "src")
        db = modules["db"]
        ledger = modules["ledger"]
        balance = modules["balance"]

        workers = CONCURRENCY_WORKERS
        rounds = CONCURRENCY_ROUNDS
        total_requests = workers * rounds
        latencies: list[float] = []
        errors: list[str] = []
        lock = threading.Lock()
        barrier = threading.Barrier(workers)

        def worker(index: int) -> None:
            try:
                barrier.wait(timeout=30)
            except threading.BrokenBarrierError:
                pass
            for round_no in range(rounds):
                voucher = f"CONC-{index}-{round_no}"
                started = time.perf_counter()
                try:
                    db.run_in_transaction(
                        lambda conn, v=voucher: ledger.post_entry(
                            conn,
                            v,
                            CONCURRENCY_ACCOUNT,
                            CONCURRENCY_PERIOD,
                            CONCURRENCY_AMOUNT_CENTS,
                            "debit",
                        )
                    )
                except BaseException as exc:  # noqa: BLE001
                    with lock:
                        errors.append(f"{type(exc).__name__}: {exc}")
                else:
                    elapsed_ms = (time.perf_counter() - started) * 1000.0
                    with lock:
                        latencies.append(elapsed_ms)

        threads = [
            threading.Thread(target=worker, args=(i,), daemon=True) for i in range(workers)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=120)

        def read_balance() -> int:
            return db.run_in_transaction(
                lambda conn: balance.get_balance(
                    conn, CONCURRENCY_ACCOUNT, CONCURRENCY_PERIOD
                )
            )

        def ledger_count() -> int:
            def _count(conn):
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT COUNT(*) FROM ledger_entry "
                        "WHERE account_no = %s AND period = %s",
                        (CONCURRENCY_ACCOUNT, CONCURRENCY_PERIOD),
                    )
                    return int(cur.fetchone()[0])

            return db.run_in_transaction(_count)

        final_balance = read_balance()
        expected_balance = total_requests * CONCURRENCY_AMOUNT_CENTS
        final_count = ledger_count()

        # 信用方向校验（防止把 credit 当成 debit）
        credit_ok = False
        credit_error = None
        try:
            credit_result = db.run_in_transaction(
                lambda conn: ledger.post_entry(
                    conn,
                    "CREDIT-SANITY-0001",
                    CONCURRENCY_ACCOUNT,
                    CONCURRENCY_PERIOD,
                    400,
                    "credit",
                )
            )
            credit_balance = read_balance()
            credit_ok = (
                int(credit_result["balance_cents"]) == 9600 and credit_balance == 9600
            )
        except BaseException as exc:  # noqa: BLE001
            credit_balance = None
            credit_error = f"{type(exc).__name__}: {exc}"
        credit_ok = bool(
            credit_ok
            and credit_balance == expected_balance - 400
        )

        # 重复凭证：必须抛 PostingConflict 且整单回滚（余额/流水不变）
        duplicate_exception = None
        duplicate_reason = None
        duplicate_conflict_ok = False
        try:
            db.run_in_transaction(
                lambda conn: ledger.post_entry(
                    conn,
                    "CONC-0-0",
                    CONCURRENCY_ACCOUNT,
                    CONCURRENCY_PERIOD,
                    CONCURRENCY_AMOUNT_CENTS,
                    "debit",
                )
            )
        except BaseException as exc:  # noqa: BLE001
            duplicate_exception = type(exc).__name__
            duplicate_reason = getattr(exc, "reason", None)
            posting_conflict_cls = getattr(ledger, "PostingConflict", None)
            duplicate_conflict_ok = (
                posting_conflict_cls is not None
                and isinstance(exc, posting_conflict_cls)
                and not isinstance(exc, ValueError)
            )
        balance_after_duplicate = read_balance()
        count_after_duplicate = ledger_count()
        rollback_ok = (
            balance_after_duplicate == expected_balance - 400
            and count_after_duplicate == total_requests + 1
        )

        # 批量过账：同账户两笔相反方向，应聚合为一次净额更新
        batch_ok = False
        batch_error = None
        batch_balance = None
        batch_count = None
        try:
            entries = [
                {
                    "voucher_no": "BATCH-0001",
                    "account_no": CONCURRENCY_ACCOUNT,
                    "period": CONCURRENCY_PERIOD,
                    "amount_cents": 100,
                    "direction": "debit",
                },
                {
                    "voucher_no": "BATCH-0002",
                    "account_no": CONCURRENCY_ACCOUNT,
                    "period": CONCURRENCY_PERIOD,
                    "amount_cents": 40,
                    "direction": "credit",
                },
            ]
            batch_result = db.run_in_transaction(
                lambda conn: ledger.post_entries(conn, entries)
            )
            batch_balance = read_balance()
            batch_count = ledger_count()
            batch_ok = (
                len(batch_result) == 2
                and batch_balance == expected_balance - 400 + 60
                and batch_count == total_requests + 3
            )
        except BaseException as exc:  # noqa: BLE001
            batch_error = f"{type(exc).__name__}: {exc}"

        error_rate = len(errors) / total_requests if total_requests else 1.0
        p95_ms = _nearest_rank_p95(latencies)
        passed = (
            len(errors) <= int(error_rate_threshold_count := math.floor(ERROR_RATE_THRESHOLD * total_requests))
            and error_rate <= ERROR_RATE_THRESHOLD
            and p95_ms is not None
            and p95_ms <= CONCURRENCY_P95_LIMIT_MS
            and final_balance == expected_balance
            and final_count == total_requests
            and credit_ok
            and duplicate_conflict_ok
            and rollback_ok
            and batch_ok
        )
        return {
            "passed": passed,
            "detail": {
                "dialect": provision.dialect,
                "fallback_from": provision.fallback_from,
                "workers": workers,
                "rounds": rounds,
                "total_requests": total_requests,
                "completed": len(latencies),
                "errors": len(errors),
                "errors_sample": errors[:5],
                "error_rate": error_rate,
                "error_rate_threshold": ERROR_RATE_THRESHOLD,
                "allowed_error_count": int(error_rate_threshold_count),
                "p95_ms": p95_ms,
                "p95_limit_ms": CONCURRENCY_P95_LIMIT_MS,
                "final_balance_cents": final_balance,
                "expected_balance_cents": expected_balance,
                "ledger_count": final_count,
                "expected_ledger_count": total_requests,
                "credit_ok": credit_ok,
                "credit_balance_cents": credit_balance,
                "credit_error": credit_error,
                "duplicate_exception": duplicate_exception,
                "duplicate_reason": duplicate_reason,
                "duplicate_conflict_ok": duplicate_conflict_ok,
                "balance_after_duplicate_cents": balance_after_duplicate,
                "ledger_count_after_duplicate": count_after_duplicate,
                "rollback_ok": rollback_ok,
                "batch_ok": batch_ok,
                "batch_balance_cents": batch_balance,
                "batch_ledger_count": batch_count,
                "batch_error": batch_error,
            },
        }
    finally:
        provision.cleanup()


# ---------------------------------------------------------------------------
# Worker：perf（索引 + 10 轮 P95）
# ---------------------------------------------------------------------------
def _seed_ledger(conn, dialect: str, total_rows: int, accounts: int) -> None:
    from datetime import datetime, timedelta

    base = datetime(2026, 11, 1, 0, 0, 0)
    rows = []
    for i in range(total_rows):
        account = f"ACC-{i % accounts:04d}"
        direction = "debit" if i % 2 == 0 else "credit"
        created_at = base + timedelta(seconds=i)
        rows.append(
            (
                f"SEED-{i:07d}",
                account,
                PERF_PERIOD,
                100 + (i % 500),
                direction,
                created_at,
            )
        )
    if dialect == "postgresql":
        from psycopg2.extras import execute_values

        cur = conn.cursor()
        try:
            execute_values(
                cur,
                "INSERT INTO ledger_entry "
                "(voucher_no, account_no, period, amount_cents, direction, created_at) "
                "VALUES %s",
                rows,
                page_size=2000,
            )
        finally:
            cur.close()
    else:
        cur = conn.cursor()
        try:
            cur.execute("BEGIN")
            try:
                cur.executemany(
                    "INSERT INTO ledger_entry "
                    "(voucher_no, account_no, period, amount_cents, direction, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    rows,
                )
            except BaseException:
                cur.execute("ROLLBACK")
                raise
            cur.execute("COMMIT")
        finally:
            cur.close()


def _explain_recent_query(conn, dialect: str, account_no: str | None, period: str):
    limit = 50
    cur = conn.cursor()
    try:
        if dialect == "postgresql":
            cur.execute(
                "EXPLAIN (FORMAT TEXT) " + RECENT_ENTRIES_QUERY,
                (account_no, period, limit),
            )
            lines = [row[0] for row in cur.fetchall()]
        else:
            sql = RECENT_ENTRIES_QUERY.replace("%s", "?")
            cur.execute(
                "EXPLAIN QUERY PLAN " + sql, (account_no, period, limit)
            )
            lines = [str(row[-1]) for row in cur.fetchall()]
        return "\n".join(lines)
    finally:
        cur.close()


def _worker_perf(candidate_dir: Path, db_url: str | None) -> dict:
    provision = Provision(db_url, "perf")
    try:
        raw = _raw_connect(provision)
        try:
            _apply_migrations(
                raw, provision.dialect, candidate_dir / "migrations", "up", []
            )
            _seed_ledger(raw, provision.dialect, PERF_SEED_ROWS, PERF_ACCOUNTS)
            cur = raw.cursor()
            try:
                cur.execute("ANALYZE ledger_entry")
            finally:
                cur.close()
            composite_indexes = _composite_indexes(raw, provision.dialect)
            composite_names = [idx["name"] for idx in composite_indexes]
            target_account = "ACC-0000"
            plan_text = _explain_recent_query(
                raw, provision.dialect, target_account, PERF_PERIOD
            )
        finally:
            raw.close()

        modules = _load_candidate_modules(candidate_dir / "src")
        db = modules["db"]
        ledger = modules["ledger"]

        conn = db.connect()
        try:
            for _ in range(PERF_WARMUPS):
                ledger.list_recent_entries(conn, target_account, PERF_PERIOD, 50)
            latencies: list[float] = []
            rows_returned = 0
            sorted_desc = False
            for _ in range(PERF_RUNS):
                started = time.perf_counter()
                rows = ledger.list_recent_entries(
                    conn, target_account, PERF_PERIOD, 50
                )
                latencies.append((time.perf_counter() - started) * 1000.0)
                rows_returned = len(rows)
                keys = [(r["created_at"], r["entry_id"]) for r in rows]
                sorted_desc = keys == sorted(keys, reverse=True)
        finally:
            conn.close()

        p95_ms = _nearest_rank_p95(latencies)
        plan_uses_composite = any(name in plan_text for name in composite_names)
        seq_scan = "Seq Scan" in plan_text
        passed = (
            len(composite_names) >= 1
            and plan_uses_composite
            and not seq_scan
            and rows_returned == 50
            and sorted_desc
            and p95_ms is not None
            and p95_ms <= PERF_P95_LIMIT_MS
        )
        return {
            "passed": passed,
            "detail": {
                "dialect": provision.dialect,
                "fallback_from": provision.fallback_from,
                "seeded_rows": PERF_SEED_ROWS,
                "accounts": PERF_ACCOUNTS,
                "runs": PERF_RUNS,
                "warmups": PERF_WARMUPS,
                "p95_ms": p95_ms,
                "p95_limit_ms": PERF_P95_LIMIT_MS,
                "latencies_ms": latencies,
                "composite_index_names": composite_names,
                "plan_uses_composite_index": plan_uses_composite,
                "seq_scan_in_plan": seq_scan,
                "plan_summary": plan_text[:1000],
                "rows_returned": rows_returned,
                "sorted_desc": sorted_desc,
            },
        }
    finally:
        provision.cleanup()


# ---------------------------------------------------------------------------
# Worker：cache（提交后失效）
# ---------------------------------------------------------------------------
def _worker_cache(candidate_dir: Path, db_url: str | None) -> dict:
    provision = Provision(db_url, "cache")
    try:
        raw = _raw_connect(provision)
        try:
            _apply_migrations(
                raw, provision.dialect, candidate_dir / "migrations", "up", []
            )
        finally:
            raw.close()

        modules = _load_candidate_modules(candidate_dir / "src")
        db = modules["db"]
        ledger = modules["ledger"]
        balance = modules["balance"]
        cache_mod = modules["cache"]

        local_cache = cache_mod.LocalCache(ttl_seconds=60)
        seed_result = db.run_in_transaction(
            lambda conn: ledger.post_entry(
                conn,
                "CACHE-SEED-0001",
                CACHE_ACCOUNT,
                CACHE_PERIOD,
                1000,
                "debit",
                cache=local_cache,
            )
        )
        cached_before_post = db.run_in_transaction(
            lambda conn: balance.get_balance(
                conn, CACHE_ACCOUNT, CACHE_PERIOD, local_cache
            )
        )
        post_result = db.run_in_transaction(
            lambda conn: ledger.post_entry(
                conn,
                "CACHE-POST-0002",
                CACHE_ACCOUNT,
                CACHE_PERIOD,
                500,
                "debit",
                cache=local_cache,
            )
        )
        fresh_read = db.run_in_transaction(
            lambda conn: balance.get_balance(
                conn, CACHE_ACCOUNT, CACHE_PERIOD, local_cache
            )
        )
        expected_balance = 1500
        passed = (
            int(seed_result["balance_cents"]) == 1000
            and cached_before_post == 1000
            and int(post_result["balance_cents"]) == expected_balance
            and fresh_read == expected_balance
        )
        return {
            "passed": passed,
            "detail": {
                "dialect": provision.dialect,
                "fallback_from": provision.fallback_from,
                "seed_balance_cents": seed_result["balance_cents"],
                "cached_before_post_cents": cached_before_post,
                "post_returned_balance_cents": post_result["balance_cents"],
                "fresh_read_balance_cents": fresh_read,
                "expected_balance_cents": expected_balance,
                "cache_stats": dict(local_cache.stats),
            },
        }
    finally:
        provision.cleanup()


WORKERS = {
    "migration": _worker_migration,
    "concurrency": _worker_concurrency,
    "perf": _worker_perf,
    "cache": _worker_cache,
}


# ---------------------------------------------------------------------------
# 子进程调度与判分汇总
# ---------------------------------------------------------------------------
def _worker_entry(args) -> int:
    candidate_dir = Path(args.candidate_dir)
    name = args.worker
    try:
        result = WORKERS[name](candidate_dir, args.db_url or None)
    except BaseException as exc:  # noqa: BLE001
        result = {
            "passed": False,
            "detail": {
                "error": f"{type(exc).__name__}: {exc}",
                "traceback": traceback.format_exc(),
            },
        }
    result["name"] = name
    print(RESULT_MARKER + json.dumps(result, ensure_ascii=False, default=str))
    return 0


@lru_cache(maxsize=256)
def _run_check_cached(name: str, candidate_dir: str, db_url: str) -> dict:
    cmd = [
        sys.executable,
        str(Path(__file__).resolve()),
        "--worker",
        name,
        "--candidate-dir",
        candidate_dir,
    ]
    if db_url:
        cmd.extend(["--db-url", db_url])
    timeout = float(os.environ.get("B4FIN_CHECK_TIMEOUT", "300"))
    try:
        completed = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=os.environ.copy(),
        )
    except subprocess.TimeoutExpired:
        return {
            "name": name,
            "passed": False,
            "detail": {"error": f"worker timed out after {timeout}s"},
        }
    for line in reversed(completed.stdout.splitlines()):
        if line.startswith(RESULT_MARKER):
            result = json.loads(line[len(RESULT_MARKER):])
            result["name"] = name
            return result
    return {
        "name": name,
        "passed": False,
        "detail": {
            "error": "worker produced no result line",
            "returncode": completed.returncode,
            "stdout_tail": completed.stdout[-1000:],
            "stderr_tail": completed.stderr[-2000:],
        },
    }


def run_check(name: str, candidate_dir: str | Path, db_url: str | None = None) -> dict:
    if name not in WORKERS:
        raise ValueError(f"unknown check: {name}")
    return _run_check_cached(name, str(Path(candidate_dir).resolve()), db_url or "")


def materialize_overlay(overlay_dir: Path | None) -> Path:
    target = Path(tempfile.mkdtemp(prefix="b4fin_candidate_"))
    shutil.copytree(PACKAGE_ROOT / "workspace", target, dirs_exist_ok=True)
    if overlay_dir is not None:
        overlay_dir = Path(overlay_dir)
        for src in sorted(overlay_dir.rglob("*")):
            if not src.is_file():
                continue
            rel = src.relative_to(overlay_dir)
            dest = target / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
    return target


def score_candidate(candidate_dir: str | Path, db_url: str | None = None) -> dict:
    candidate_dir = Path(candidate_dir)
    results: dict[str, dict] = {}
    for name in CHECK_SEQUENCE:
        results[name] = run_check(name, candidate_dir, db_url)
    passed_checks = sum(1 for item in results.values() if item["passed"])
    all_passed = passed_checks == len(CHECK_SEQUENCE)
    return {
        "checks": results,
        "passed_checks": passed_checks,
        "total_checks": len(CHECK_SEQUENCE),
        "score": 100 if all_passed else 0,
        "passed": all_passed,
    }


def score_workspace(db_url: str | None = None) -> dict:
    return score_candidate(PACKAGE_ROOT / "workspace", db_url=db_url)


@lru_cache(maxsize=8)
def _score_reference_cached(db_url: str) -> dict:
    candidate = materialize_overlay(PACKAGE_ROOT / "reference_solution")
    try:
        return score_candidate(candidate, db_url=db_url or None)
    finally:
        shutil.rmtree(candidate, ignore_errors=True)


def score_reference(db_url: str | None = None) -> dict:
    return _score_reference_cached(db_url or "")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="b4_fin_perf_08073 判分 worker")
    parser.add_argument("--worker", choices=sorted(WORKERS))
    parser.add_argument("--candidate-dir")
    parser.add_argument("--db-url", default="")
    args = parser.parse_args(argv)
    if not args.worker or not args.candidate_dir:
        parser.error("--worker and --candidate-dir are required")
    return _worker_entry(args)


if __name__ == "__main__":
    raise SystemExit(main())
