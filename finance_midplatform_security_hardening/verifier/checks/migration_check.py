"""迁移检查：up.sql 后加固结构齐全、种子数据保留、down.sql 后 schema 与初始完全一致。"""
from __future__ import annotations

import pathlib
import sqlite3
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from common import (  # noqa: E402
    emit,
    parse_solution_args,
    table_columns,
    table_exists,
    temp_database,
)

REQUIRED_LEDGER_COLUMNS = ("created_by", "ip_hash", "action")
REQUIRED_AUDIT_LOG_COLUMNS = ("actor", "action", "resource", "ip_hash", "created_at")
EXPECTED_SEED_ACCOUNTS = 3


def snapshot_schema(conn: sqlite3.Connection) -> tuple:
    tables = []
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    ).fetchall()
    for (name,) in rows:
        cols = tuple(
            (r[1], r[2], r[3], r[4], r[5])
            for r in conn.execute(f"PRAGMA table_info({name})").fetchall()
        )
        fks = tuple(
            sorted(
                (r[2], r[3], r[4], r[5], r[6], r[7])
                for r in conn.execute(f"PRAGMA foreign_key_list({name})").fetchall()
            )
        )
        indexes = []
        for idx in conn.execute(f"PRAGMA index_list({name})").fetchall():
            idx_name, unique, origin, partial = idx[1], idx[2], idx[3], idx[4]
            if idx_name.startswith("sqlite_autoindex"):
                continue
            idx_cols = tuple(r[2] for r in conn.execute(f"PRAGMA index_info({idx_name})").fetchall())
            indexes.append((idx_name, unique, partial, idx_cols))
        tables.append((name, cols, fks, tuple(sorted(indexes))))
    return tuple(tables)


def _unique_index_on(conn: sqlite3.Connection, table: str, column: str) -> bool:
    for idx in conn.execute(f"PRAGMA index_list({table})").fetchall():
        if not idx[2]:
            continue
        cols = [r[2] for r in conn.execute(f"PRAGMA index_info({idx[1]})").fetchall()]
        if cols == [column]:
            return True
    return False


def run_migration_check(workspace_dir: pathlib.Path, solution_dir: pathlib.Path) -> list[str]:
    violations: list[str] = []
    try:
        with temp_database(workspace_dir, solution_dir, apply_up=False, apply_seed=True) as db_path:
            up_sql = solution_dir / "migrations" / "up.sql"
            down_sql = solution_dir / "migrations" / "down.sql"
            if not up_sql.is_file():
                return ["missing_up_sql: 缺少 migrations/up.sql"]
            if not down_sql.is_file():
                return ["missing_down_sql: 缺少 migrations/down.sql"]
            # 在 up 之前重建一个“纯初始 schema + 种子”的库用于前后比对
            base_db = db_path.with_name("base.db")
            conn = sqlite3.connect(str(base_db))
            try:
                conn.executescript((workspace_dir / "schema.sql").read_text(encoding="utf-8"))
                conn.executescript((workspace_dir / "seed_data.sql").read_text(encoding="utf-8"))
                conn.commit()
                base_snapshot = snapshot_schema(conn)
            finally:
                conn.close()

            conn = sqlite3.connect(str(db_path))
            try:
                conn.executescript(up_sql.read_text(encoding="utf-8"))
                conn.commit()

                ledger_cols = table_columns(conn, "ledger_entries")
                for col in REQUIRED_LEDGER_COLUMNS:
                    if col not in ledger_cols:
                        violations.append(f"missing_ledger_column: {col}")
                session_cols = table_columns(conn, "sessions")
                if "token_hash" not in session_cols:
                    violations.append("missing_session_column: token_hash")
                if not table_exists(conn, "audit_logs"):
                    violations.append("missing_audit_logs_table")
                else:
                    audit_cols = table_columns(conn, "audit_logs")
                    for col in REQUIRED_AUDIT_LOG_COLUMNS:
                        if col not in audit_cols:
                            violations.append(f"missing_audit_logs_column: {col}")
                if not _unique_index_on(conn, "ledger_entries", "idempotency_key"):
                    violations.append("missing_idempotency_unique_index")

                seed_accounts = conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]
                if seed_accounts != EXPECTED_SEED_ACCOUNTS:
                    violations.append(f"seed_accounts_changed_after_up: {seed_accounts}")
                seed_entries = conn.execute(
                    "SELECT COUNT(*) FROM ledger_entries WHERE idempotency_key IN ('seed-001', 'seed-002')"
                ).fetchone()[0]
                if seed_entries != 2:
                    violations.append(f"seed_ledger_entries_changed_after_up: {seed_entries}")
            finally:
                conn.close()

            if violations:
                return violations

            conn = sqlite3.connect(str(db_path))
            try:
                conn.executescript(down_sql.read_text(encoding="utf-8"))
                conn.commit()
                after_snapshot = snapshot_schema(conn)
                if after_snapshot != base_snapshot:
                    violations.append("down_sql_does_not_restore_initial_schema")
                if table_exists(conn, "audit_logs"):
                    violations.append("audit_logs_survived_down")
                seed_accounts = conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]
                if seed_accounts != EXPECTED_SEED_ACCOUNTS:
                    violations.append(f"seed_accounts_changed_after_down: {seed_accounts}")
            finally:
                conn.close()
    except Exception as exc:  # noqa: BLE001
        violations.append(f"migration_error: {type(exc).__name__}: {exc}")
    return violations


def main(argv: list[str] | None = None) -> int:
    workspace, solution = parse_solution_args(argv)
    return emit("migration_check", run_migration_check(workspace, solution))


if __name__ == "__main__":
    raise SystemExit(main())