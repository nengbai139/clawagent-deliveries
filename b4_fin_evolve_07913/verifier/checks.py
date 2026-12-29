#!/usr/bin/env python3
"""财务中台跨模块功能演进 · 判分检查实现。

每个检查都在独立子进程中执行（`verifier/checks.py --worker <name>`），
这样候选代码里对同名模块的 import 不会在 workspace / reference 之间互相污染。

检查项：
  migration     全新空库 up -> down -> up，并验证 account_balance 唯一约束
  cross_module  单笔过账写 ledger_entry + 更新 account_balance + 写 2 行 journal_line
  concurrency   10 轮 × 8 并发，P95 <= 500ms、错误率 <= 5%、最终余额不丢更新
  rollback      唯一约束冲突（重复凭证 / 明细唯一键 / 余额唯一约束）整单回滚
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATABASE_URL = "postgresql://finlab:finlab@127.0.0.1:55434/fin_evolve"

# 阈值均可通过环境变量覆盖（回滚值即默认值，见 docs/orders/16926.md）
ERROR_RATE_THRESHOLD = float(os.environ.get("B4FIN_ERROR_RATE_THRESHOLD", "0.05"))
P95_LIMIT_MS = float(os.environ.get("B4FIN_P95_LIMIT_MS", "500.0"))
CONCURRENCY_ROUNDS = int(os.environ.get("B4FIN_CONCURRENCY_ROUNDS", "10"))
CONCURRENCY_WORKERS = int(os.environ.get("B4FIN_CONCURRENCY_WORKERS", "8"))
MUTATION_MIN_KILL_RATE = float(os.environ.get("B4FIN_MUTATION_MIN_KILL_RATE", "0.80"))
CONCURRENCY_AMOUNT_CENTS = 100

CHECK_NAMES = ("migration", "cross_module", "concurrency", "rollback")

REQUIRED_TABLES = ("ledger_entry", "account_balance", "journal_line")
BALANCE_UNIQUE_COLUMNS = ["account_no", "period"]


# ---------------------------------------------------------------------------
# 迁移脚本解析与 SQLite DDL 适配
# ---------------------------------------------------------------------------
def _migration_section(text: str, direction: str) -> str:
    marker = re.compile(rf"^\s*--\s*migrate:{direction}\s*$", re.IGNORECASE | re.MULTILINE)
    match = marker.search(text)
    if match is None:
        return ""
    rest = text[match.end():]
    next_marker = re.search(
        r"^\s*--\s*migrate:(up|down)\s*$", rest, re.IGNORECASE | re.MULTILINE
    )
    return rest[: next_marker.start()] if next_marker else rest


def _split_statements(sql: str) -> list[str]:
    return [stmt.strip() for stmt in sql.split(";") if stmt.strip()]


def _translate_sqlite_ddl(sql: str) -> str:
    sql = re.sub(
        r"\bBIGSERIAL\s+PRIMARY\s+KEY\b",
        "INTEGER PRIMARY KEY AUTOINCREMENT",
        sql,
        flags=re.IGNORECASE,
    )
    sql = re.sub(
        r"ALTER\s+TABLE\s+(\w+)\s+ADD\s+CONSTRAINT\s+(\w+)\s+UNIQUE\s*\(([^)]*)\)",
        r"CREATE UNIQUE INDEX \2 ON \1 (\3)",
        sql,
        flags=re.IGNORECASE,
    )
    sql = re.sub(
        r"ALTER\s+TABLE\s+\w+\s+DROP\s+CONSTRAINT\s+(?:IF\s+EXISTS\s+)?(\w+)",
        r"DROP INDEX IF EXISTS \1",
        sql,
        flags=re.IGNORECASE,
    )
    return sql


# ---------------------------------------------------------------------------
# 数据库供给：PostgreSQL 独立 schema，或 SQLite 临时文件
# ---------------------------------------------------------------------------
class Provision:
    def __init__(self, db_url: str, label: str):
        self.requested_url = db_url
        self.label = label
        self.fallback_from: str | None = None
        self._old_env: dict[str, str | None] = {}
        self._cleanup_sqlite = False
        self.sqlite_path: str | None = None
        self.schema: str | None = None

        if db_url.startswith("sqlite://"):
            self.dialect = "sqlite"
            self._setup_sqlite(db_url[len("sqlite://"):])
        else:
            self.dialect = "postgresql"
            try:
                import psycopg2

                conn = psycopg2.connect(db_url, connect_timeout=2)
                conn.autocommit = True
                self.schema = f"b4fin_{label}_{uuid.uuid4().hex[:8]}"
                with conn.cursor() as cur:
                    cur.execute(f'CREATE SCHEMA "{self.schema}"')
                conn.close()
                sep = "&" if "?" in db_url else "?"
                self.env_url = f"{db_url}{sep}options=-csearch_path%3D{self.schema}"
            except Exception as exc:  # PostgreSQL 不可达 -> SQLite 等效回退
                self.dialect = "sqlite"
                self.fallback_from = f"{db_url} ({type(exc).__name__})"
                self.requested_url = "sqlite://"
                self._setup_sqlite("")

        self._old_env = {
            "B4FIN_DATABASE_URL": os.environ.get("B4FIN_DATABASE_URL"),
            "B4FIN_SQLITE_PATH": os.environ.get("B4FIN_SQLITE_PATH"),
        }
        os.environ["B4FIN_DATABASE_URL"] = self.env_url
        if self.dialect == "sqlite" and self.sqlite_path:
            os.environ["B4FIN_SQLITE_PATH"] = self.sqlite_path

    def _setup_sqlite(self, path: str) -> None:
        if not path or path == ":memory:":
            fd, created = tempfile.mkstemp(prefix=f"b4fin_{self.label}_", suffix=".sqlite")
            os.close(fd)
            os.unlink(created)
            path = created
        else:
            p = Path(path)
            p.parent.mkdir(parents=True, exist_ok=True)
            if p.exists():
                p.unlink()
            path = str(p)
        self.sqlite_path = path
        self._cleanup_sqlite = True
        self.env_url = f"sqlite:///{path}"
        conn = sqlite3.connect(path, timeout=15.0, isolation_level=None)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.close()

    def raw_connection(self):
        if self.dialect == "sqlite":
            conn = sqlite3.connect(
                self.sqlite_path, timeout=15.0, isolation_level=None
            )
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("PRAGMA busy_timeout = 15000")
            return conn
        import psycopg2

        conn = psycopg2.connect(self.requested_url, connect_timeout=2)
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute(f'SET search_path TO "{self.schema}"')
        return conn

    def execute_raw(self, sql: str, params=()) -> None:
        conn = self.raw_connection()
        try:
            if self.dialect == "sqlite":
                sql = _translate_sqlite_ddl(sql).replace("%s", "?")
                conn.execute(sql, tuple(params) if params else ())
            else:
                with conn.cursor() as cur:
                    if params:
                        cur.execute(sql, tuple(params))
                    else:
                        cur.execute(sql)
        finally:
            conn.close()

    def query_raw(self, sql: str, params=()) -> list[tuple]:
        conn = self.raw_connection()
        try:
            if self.dialect == "sqlite":
                sql = sql.replace("%s", "?")
                rows = conn.execute(sql, tuple(params) if params else ()).fetchall()
            else:
                with conn.cursor() as cur:
                    cur.execute(sql, tuple(params) if params else None)
                    rows = cur.fetchall()
            return [tuple(row) for row in rows]
        finally:
            conn.close()

    def cleanup(self) -> None:
        for key, value in self._old_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        if self.dialect == "postgresql" and self.schema:
            try:
                import psycopg2

                conn = psycopg2.connect(self.requested_url, connect_timeout=2)
                conn.autocommit = True
                with conn.cursor() as cur:
                    cur.execute(f'DROP SCHEMA IF EXISTS "{self.schema}" CASCADE')
                conn.close()
            except Exception:
                pass
        elif self.sqlite_path and self._cleanup_sqlite:
            for suffix in ("", "-wal", "-shm"):
                try:
                    os.unlink(self.sqlite_path + suffix)
                except OSError:
                    pass


# ---------------------------------------------------------------------------
# 迁移
# ---------------------------------------------------------------------------
def _migration_files(workspace_root: Path) -> list[Path]:
    mig_dir = Path(workspace_root) / "migrations"
    files = sorted(mig_dir.glob("V*__*.sql"))
    if not files:
        raise RuntimeError(f"未找到迁移文件：{mig_dir}/V*__*.sql")
    return files


def _apply_migrations(prov: Provision, workspace_root: Path, direction: str) -> list[str]:
    files = _migration_files(workspace_root)
    ordered = files if direction == "up" else list(reversed(files))
    applied: list[str] = []
    for path in ordered:
        sql = _migration_section(path.read_text(encoding="utf-8"), direction)
        if not sql.strip():
            continue
        for stmt in _split_statements(sql):
            prov.execute_raw(stmt)
        applied.append(f"{path.name}:{direction}")
    return applied


def _list_tables(prov: Provision) -> list[str]:
    if prov.dialect == "sqlite":
        rows = prov.query_raw(
            "SELECT name FROM sqlite_master WHERE type = 'table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
        return [row[0] for row in rows]
    rows = prov.query_raw(
        "SELECT table_name FROM information_schema.tables "
        "WHERE table_schema = current_schema() AND table_type = 'BASE TABLE' "
        "ORDER BY table_name"
    )
    return [row[0] for row in rows]


def _unique_balance_columns(prov: Provision) -> list[list[str]]:
    found: list[list[str]] = []
    if prov.dialect == "sqlite":
        conn = prov.raw_connection()
        try:
            for row in conn.execute("PRAGMA index_list('account_balance')").fetchall():
                if int(row[2]) != 1:
                    continue
                cols = [
                    info[2]
                    for info in conn.execute(f"PRAGMA index_info('{row[1]}')").fetchall()
                ]
                found.append(cols)
        finally:
            conn.close()
        return found

    rows = prov.query_raw(
        """
        SELECT c.conname, array_agg(a.attname ORDER BY k.ord)
        FROM pg_constraint c
        JOIN LATERAL unnest(c.conkey) WITH ORDINALITY AS k(attnum, ord) ON TRUE
        JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = k.attnum
        WHERE c.conrelid = to_regclass('account_balance') AND c.contype IN ('u', 'p')
        GROUP BY c.conname
        """
    )
    for _name, cols in rows:
        found.append(list(cols))
    idx_rows = prov.query_raw(
        """
        SELECT i.relname, array_agg(a.attname ORDER BY k.ord)
        FROM pg_index x
        JOIN pg_class i ON i.oid = x.indexrelid
        JOIN pg_class t ON t.oid = x.indrelid
        JOIN LATERAL unnest(x.indkey) WITH ORDINALITY AS k(attnum, ord) ON TRUE
        JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = k.attnum
        WHERE t.relname = 'account_balance' AND x.indisunique
        GROUP BY i.relname
        """
    )
    for _name, cols in idx_rows:
        found.append(list(cols))
    return found


def check_migration(workspace_root: Path, src_dir: Path, db_url: str) -> dict:
    prov = Provision(db_url, "migration")
    try:
        detail: dict = {
            "dialect": prov.dialect,
            "fallback_from": prov.fallback_from,
            "steps": [],
        }
        detail["steps"].extend(_apply_migrations(prov, workspace_root, "up"))
        tables_first = _list_tables(prov)
        unique_first = _unique_balance_columns(prov)

        detail["steps"].extend(_apply_migrations(prov, workspace_root, "down"))
        tables_down = _list_tables(prov)

        detail["steps"].extend(_apply_migrations(prov, workspace_root, "up"))
        tables_second = _list_tables(prov)
        unique_second = _unique_balance_columns(prov)

        ok_up = set(REQUIRED_TABLES).issubset(set(tables_first)) and set(
            REQUIRED_TABLES
        ).issubset(set(tables_second))
        ok_down = len(tables_down) == 0
        ok_unique = any(
            set(cols) == set(BALANCE_UNIQUE_COLUMNS) for cols in unique_first
        ) and any(
            set(cols) == set(BALANCE_UNIQUE_COLUMNS) for cols in unique_second
        )
        detail.update(
            {
                "tables_after_first_up": tables_first,
                "balance_unique_columns_after_first_up": unique_first,
                "tables_after_down": tables_down,
                "tables_after_second_up": tables_second,
                "balance_unique_columns_after_second_up": unique_second,
                "up_down_up": bool(ok_up and ok_down and ok_unique),
                "unique_constraint_present": bool(ok_unique),
            }
        )
        return {"passed": bool(ok_up and ok_down and ok_unique), "detail": detail}
    finally:
        prov.cleanup()


# ---------------------------------------------------------------------------
# 候选代码加载与小工具
# ---------------------------------------------------------------------------
def _load_candidate(src_dir: Path) -> dict:
    src = str(Path(src_dir).resolve())
    if src not in sys.path:
        sys.path.insert(0, src)
    import importlib

    importlib.invalidate_caches()
    modules = {}
    for name in ("db", "balance_service", "journal_service", "ledger_service"):
        modules[name] = importlib.import_module(name)
    return modules


def _open_candidate_conn(db_module):
    return db_module.connect()


def _close_quietly(conn) -> None:
    try:
        conn.close()
    except Exception:
        pass


def _post_entry(ledger_module, conn, **kwargs):
    return ledger_module.post_entry(conn, **kwargs)


def check_cross_module(workspace_root: Path, src_dir: Path, db_url: str) -> dict:
    prov = Provision(db_url, "cross")
    try:
        _apply_migrations(prov, workspace_root, "up")
        modules = _load_candidate(src_dir)
        db = modules["db"]
        ledger = modules["ledger_service"]

        conn = _open_candidate_conn(db)
        try:
            first = _post_entry(
                ledger,
                conn,
                voucher_no="V-CROSS-0001",
                account_no="ACC-1001",
                period="2026-01",
                amount_cents=12500,
                direction="debit",
                counter_account_no="CASH-001",
            )
            second = _post_entry(
                ledger,
                conn,
                voucher_no="V-CROSS-0002",
                account_no="ACC-1001",
                period="2026-01",
                amount_cents=5000,
                direction="credit",
                counter_account_no="CASH-001",
            )
        finally:
            _close_quietly(conn)

        entries = prov.query_raw(
            "SELECT voucher_no, account_no, period, amount_cents, direction "
            "FROM ledger_entry ORDER BY entry_id"
        )
        balances = prov.query_raw(
            "SELECT balance_cents FROM account_balance "
            "WHERE account_no = %s AND period = %s",
            ("ACC-1001", "2026-01"),
        )
        lines = prov.query_raw(
            "SELECT line_no, account_no, period, debit_cents, credit_cents "
            "FROM journal_line ORDER BY entry_id, line_no"
        )

        balance_cents = int(balances[0][0]) if balances else None
        entries_ok = len(entries) == 2 and entries[0][0] == "V-CROSS-0001" and entries[1][0] == "V-CROSS-0002"
        balance_ok = balance_cents == 7500
        lines_ok = len(lines) == 4
        debit_total = sum(int(r[3]) for r in lines)
        credit_total = sum(int(r[4]) for r in lines)
        double_entry_ok = debit_total == credit_total == 17500
        expected_lines = {(1, "ACC-1001", 12500, 0), (2, "CASH-001", 0, 12500), (1, "ACC-1001", 0, 5000), (2, "CASH-001", 5000, 0)}
        line_content_ok = {
            (int(r[0]), r[1], int(r[3]), int(r[4])) for r in lines
        } == expected_lines
        returns_ok = (
            isinstance(first, dict)
            and isinstance(second, dict)
            and first.get("balance_cents") == 12500
            and second.get("balance_cents") == 7500
            and first.get("journal_lines") == 2
            and second.get("journal_lines") == 2
        )
        passed = bool(entries_ok and balance_ok and lines_ok and double_entry_ok and line_content_ok and returns_ok)
        detail = {
            "dialect": prov.dialect,
            "fallback_from": prov.fallback_from,
            "ledger_rows": len(entries),
            "balance_cents": balance_cents,
            "journal_line_rows": len(lines),
            "debit_total_cents": debit_total,
            "credit_total_cents": credit_total,
            "entries_ok": entries_ok,
            "balance_ok": balance_ok,
            "lines_ok": lines_ok,
            "double_entry_ok": double_entry_ok,
            "line_content_ok": line_content_ok,
            "returns_ok": returns_ok,
            "first_result": first if isinstance(first, dict) else repr(first),
            "second_result": second if isinstance(second, dict) else repr(second),
        }
        return {"passed": passed, "detail": detail}
    finally:
        prov.cleanup()


# ---------------------------------------------------------------------------
# 并发
# ---------------------------------------------------------------------------
def _nearest_rank_p95(samples: list[float]) -> float:
    if not samples:
        return float("inf")
    ordered = sorted(samples)
    rank = max(1, math.ceil(0.95 * len(ordered)))
    return float(ordered[rank - 1])


def check_concurrency(workspace_root: Path, src_dir: Path, db_url: str) -> dict:
    prov = Provision(db_url, "concurrency")
    try:
        _apply_migrations(prov, workspace_root, "up")
        prov.execute_raw(
            "INSERT INTO account_balance (account_no, period, balance_cents) "
            "VALUES (%s, %s, %s)",
            ("ACC-CONC-001", "2026-02", 0),
        )
        modules = _load_candidate(src_dir)
        db = modules["db"]
        ledger = modules["ledger_service"]

        total_requests = CONCURRENCY_ROUNDS * CONCURRENCY_WORKERS
        durations: list[float] = []
        errors: list[str] = []
        guard = threading.Lock()

        def worker(round_idx: int, idx: int, barrier: threading.Barrier) -> None:
            conn = None
            try:
                conn = _open_candidate_conn(db)
                barrier.wait(timeout=30)
                started = time.perf_counter()
                _post_entry(
                    ledger,
                    conn,
                    voucher_no=f"V-CONC-{round_idx:02d}-{idx:02d}",
                    account_no="ACC-CONC-001",
                    period="2026-02",
                    amount_cents=CONCURRENCY_AMOUNT_CENTS,
                    direction="debit",
                    counter_account_no="CASH-001",
                )
                elapsed_ms = (time.perf_counter() - started) * 1000.0
                with guard:
                    durations.append(elapsed_ms)
            except Exception as exc:
                with guard:
                    errors.append(f"{type(exc).__name__}: {exc}")
            finally:
                if conn is not None:
                    _close_quietly(conn)

        for round_idx in range(CONCURRENCY_ROUNDS):
            barrier = threading.Barrier(CONCURRENCY_WORKERS)
            threads = [
                threading.Thread(
                    target=worker, args=(round_idx, idx, barrier), daemon=True
                )
                for idx in range(CONCURRENCY_WORKERS)
            ]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=60)
            for thread in threads:
                if thread.is_alive():
                    with guard:
                        errors.append("TimeoutError: worker thread still alive")

        completed = len(durations)
        error_count = len(errors)
        error_rate = error_count / total_requests if total_requests else 1.0
        p95_ms = _nearest_rank_p95(durations)
        contention_count = sum(1 for sample in durations if sample > P95_LIMIT_MS)

        balance_rows = prov.query_raw(
            "SELECT balance_cents FROM account_balance "
            "WHERE account_no = %s AND period = %s",
            ("ACC-CONC-001", "2026-02"),
        )
        actual_balance = int(balance_rows[0][0]) if balance_rows else 0
        ledger_count = int(
            prov.query_raw(
                "SELECT COUNT(*) FROM ledger_entry WHERE account_no = %s AND period = %s",
                ("ACC-CONC-001", "2026-02"),
            )[0][0]
        )
        journal_count = int(
            prov.query_raw("SELECT COUNT(*) FROM journal_line WHERE period = %s", ("2026-02",))[0][0]
        )
        expected_balance = total_requests * CONCURRENCY_AMOUNT_CENTS

        passed = bool(
            completed == total_requests
            and error_rate <= ERROR_RATE_THRESHOLD
            and p95_ms <= P95_LIMIT_MS
            and actual_balance == expected_balance
            and ledger_count == total_requests
            and journal_count == 2 * total_requests
        )
        detail = {
            "dialect": prov.dialect,
            "fallback_from": prov.fallback_from,
            "rounds": CONCURRENCY_ROUNDS,
            "workers": CONCURRENCY_WORKERS,
            "total_requests": total_requests,
            "completed": completed,
            "error_count": error_count,
            "error_rate": round(error_rate, 6),
            "error_rate_threshold": ERROR_RATE_THRESHOLD,
            "p95_ms": round(p95_ms, 3) if durations else None,
            "p95_limit_ms": P95_LIMIT_MS,
            "contention_count": contention_count,
            "expected_balance_cents": expected_balance,
            "actual_balance_cents": actual_balance,
            "ledger_entry_count": ledger_count,
            "journal_line_count": journal_count,
            "sample_errors": errors[:3],
        }
        return {"passed": passed, "detail": detail}
    finally:
        prov.cleanup()


# ---------------------------------------------------------------------------
# 唯一约束冲突回滚
# ---------------------------------------------------------------------------
def check_rollback(workspace_root: Path, src_dir: Path, db_url: str) -> dict:
    prov = Provision(db_url, "rollback")
    try:
        _apply_migrations(prov, workspace_root, "up")
        modules = _load_candidate(src_dir)
        db = modules["db"]
        balance_service = modules["balance_service"]
        journal_service = modules["journal_service"]
        ledger = modules["ledger_service"]
        PostingConflict = getattr(ledger, "PostingConflict", None)

        def snapshot() -> dict:
            ledger_count = int(prov.query_raw("SELECT COUNT(*) FROM ledger_entry")[0][0])
            journal_count = int(prov.query_raw("SELECT COUNT(*) FROM journal_line")[0][0])
            balance_rows = prov.query_raw(
                "SELECT balance_cents FROM account_balance "
                "WHERE account_no = %s AND period = %s",
                ("ACC-RB-001", "2026-03"),
            )
            return {
                "ledger_entries": ledger_count,
                "journal_lines": journal_count,
                "balance_cents": int(balance_rows[0][0]) if balance_rows else None,
            }

        def try_post(**kwargs):
            conn = _open_candidate_conn(db)
            try:
                try:
                    result = _post_entry(ledger, conn, **kwargs)
                    return result, None
                except Exception as exc:
                    return None, exc
            finally:
                _close_quietly(conn)

        first, first_exc = try_post(
            voucher_no="V-RB-0001",
            account_no="ACC-RB-001",
            period="2026-03",
            amount_cents=1000,
            direction="debit",
            counter_account_no="CASH-001",
        )
        baseline = snapshot()
        baseline_ok = (
            first_exc is None
            and baseline == {"ledger_entries": 1, "journal_lines": 2, "balance_cents": 1000}
        )

        # 1) 重复凭证号 -> ledger_entry.voucher_no 唯一约束冲突
        _dup_result, dup_exc = try_post(
            voucher_no="V-RB-0001",
            account_no="ACC-RB-001",
            period="2026-03",
            amount_cents=2000,
            direction="debit",
            counter_account_no="CASH-001",
        )
        after_dup = snapshot()
        dup_ok = (
            PostingConflict is not None
            and isinstance(dup_exc, PostingConflict)
            and after_dup == baseline
            and baseline_ok
        )

        # 2) 明细唯一键冲突 (journal_line UNIQUE(entry_id, line_no))：写两行同 line_no
        original_journal = journal_service.post_journal_lines

        def duplicate_journal_lines(conn, **kwargs):
            entry_id = kwargs["entry_id"]
            account_no = kwargs["account_no"]
            period = kwargs["period"]
            amount = int(kwargs["amount_cents"])
            conn.execute(
                "INSERT INTO journal_line "
                "(entry_id, line_no, account_no, period, debit_cents, credit_cents) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (entry_id, 1, account_no, period, amount, 0),
            )
            conn.execute(
                "INSERT INTO journal_line "
                "(entry_id, line_no, account_no, period, debit_cents, credit_cents) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (entry_id, 1, account_no, period, 0, amount),
            )
            return []

        journal_service.post_journal_lines = duplicate_journal_lines
        try:
            _j_result, journal_exc = try_post(
                voucher_no="V-RB-0002",
                account_no="ACC-RB-002",
                period="2026-03",
                amount_cents=700,
                direction="debit",
                counter_account_no="CASH-001",
            )
        finally:
            journal_service.post_journal_lines = original_journal
        after_journal = snapshot()
        journal_leftover = int(
            prov.query_raw(
                "SELECT COUNT(*) FROM ledger_entry WHERE voucher_no = %s", ("V-RB-0002",)
            )[0][0]
        )
        journal_ok = (
            PostingConflict is not None
            and isinstance(journal_exc, PostingConflict)
            and after_journal == baseline
            and journal_leftover == 0
        )

        # 3) 余额唯一约束冲突：注入 db.UniqueConstraintError
        original_balance = balance_service.apply_delta
        error_cls = getattr(db, "UniqueConstraintError", RuntimeError)

        def raise_unique_conflict(*args, **kwargs):
            raise error_cls("injected: uq_account_balance_account_period")

        balance_service.apply_delta = raise_unique_conflict
        try:
            _b_result, balance_exc = try_post(
                voucher_no="V-RB-0003",
                account_no="ACC-RB-003",
                period="2026-03",
                amount_cents=900,
                direction="debit",
                counter_account_no="CASH-001",
            )
        finally:
            balance_service.apply_delta = original_balance
        after_balance = snapshot()
        balance_leftover = int(
            prov.query_raw(
                "SELECT COUNT(*) FROM ledger_entry WHERE voucher_no = %s", ("V-RB-0003",)
            )[0][0]
        )
        extra_account = int(
            prov.query_raw(
                "SELECT COUNT(*) FROM account_balance WHERE account_no = %s",
                ("ACC-RB-003",),
            )[0][0]
        )
        balance_ok = (
            PostingConflict is not None
            and isinstance(balance_exc, PostingConflict)
            and after_balance == baseline
            and balance_leftover == 0
            and extra_account == 0
        )

        passed = bool(baseline_ok and dup_ok and journal_ok and balance_ok)
        detail = {
            "dialect": prov.dialect,
            "fallback_from": prov.fallback_from,
            "baseline_snapshot": baseline,
            "baseline_ok": baseline_ok,
            "duplicate_voucher_conflict": dup_ok,
            "duplicate_voucher_exception": type(dup_exc).__name__ if dup_exc else None,
            "journal_unique_conflict": journal_ok,
            "journal_exception": type(journal_exc).__name__ if journal_exc else None,
            "journal_after": after_journal,
            "balance_unique_conflict": balance_ok,
            "balance_exception": type(balance_exc).__name__ if balance_exc else None,
            "balance_after": after_balance,
            "posting_conflict_class_present": PostingConflict is not None,
        }
        return {"passed": passed, "detail": detail}
    finally:
        prov.cleanup()


CHECK_FUNCTIONS = {
    "migration": check_migration,
    "cross_module": check_cross_module,
    "concurrency": check_concurrency,
    "rollback": check_rollback,
}


# ---------------------------------------------------------------------------
# 子进程入口（worker）与父进程调用封装
# ---------------------------------------------------------------------------
def _worker_main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", required=True, choices=sorted(CHECK_FUNCTIONS))
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--src", required=True)
    parser.add_argument("--db-url", default=None)
    parser.add_argument("--result", required=True)
    args = parser.parse_args(argv)

    db_url = args.db_url or os.environ.get("B4FIN_DATABASE_URL") or DEFAULT_DATABASE_URL
    result_path = Path(args.result)
    try:
        func = CHECK_FUNCTIONS[args.worker]
        result = func(Path(args.workspace).resolve(), Path(args.src).resolve(), db_url)
    except Exception as exc:
        result = {
            "passed": False,
            "detail": {"error": f"{type(exc).__name__}: {exc}"},
        }
    result_path.write_text(json.dumps(result, ensure_ascii=False, default=str), encoding="utf-8")
    return 0


def run_check(
    name: str,
    workspace_root: Path,
    src_dir: Path,
    db_url: str | None = None,
    timeout: int = 180,
) -> dict:
    """在独立子进程中运行单项检查，返回 {"name","passed","detail"}。"""
    if name not in CHECK_FUNCTIONS:
        raise ValueError(f"未知检查项：{name}")
    with tempfile.TemporaryDirectory(prefix=f"b4fin_check_{name}_") as tmp:
        result_path = Path(tmp) / "result.json"
        cmd = [
            sys.executable,
            str(Path(__file__).resolve()),
            "--worker",
            name,
            "--workspace",
            str(Path(workspace_root).resolve()),
            "--src",
            str(Path(src_dir).resolve()),
            "--result",
            str(result_path),
        ]
        if db_url:
            cmd += ["--db-url", db_url]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return {
                "name": name,
                "passed": False,
                "detail": {"error": f"check timed out after {timeout}s"},
            }
        if not result_path.exists():
            return {
                "name": name,
                "passed": False,
                "detail": {
                    "error": "worker produced no result",
                    "returncode": proc.returncode,
                    "stdout": proc.stdout[-1000:],
                    "stderr": proc.stderr[-1000:],
                },
            }
        payload = json.loads(result_path.read_text(encoding="utf-8"))
        return {
            "name": name,
            "passed": bool(payload.get("passed")),
            "detail": payload.get("detail", {}),
        }


if __name__ == "__main__":
    raise SystemExit(_worker_main())
