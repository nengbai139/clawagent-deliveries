#!/usr/bin/env python3
"""空库迁移校验：up 后校验表/列/约束，down 后确认表已删除。"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

import psycopg
from psycopg import sql

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import ROOT, database_url, fail, pass_  # noqa: E402

MIGRATIONS_DIR = ROOT / "reference" / "migrations"
EXPECTED_TABLES = ["ledger_entry", "ledger_raw"]
EXPECTED_CONSTRAINTS = {
    "ledger_entry_pkey",
    "uq_ledger_entry_batch_id",
    "ck_ledger_entry_period",
    "ledger_raw_pkey",
    "ck_ledger_raw_period",
}
EXPECTED_COLUMNS = {
    "ledger_entry": [
        "entry_id",
        "batch_id",
        "account_no",
        "amount_cents",
        "period",
        "created_at",
    ],
    "ledger_raw": [
        "raw_id",
        "batch_id",
        "account_no",
        "amount_cents",
        "period",
        "created_at",
    ],
}


def _run_script(conn: psycopg.Connection, sql_text: str) -> None:
    for statement in sql_text.split(";"):
        cleaned = statement.strip()
        if cleaned:
            conn.execute(cleaned)


def _connect(dsn: str, schema_name: str, *, autocommit: bool = False) -> psycopg.Connection:
    return psycopg.connect(
        dsn, autocommit=autocommit, options=f"-c search_path={schema_name}"
    )


def main() -> int:
    dsn = database_url()
    schema_name = f"finobs_migcheck_{uuid.uuid4().hex[:10]}"
    try:
        admin = psycopg.connect(dsn, autocommit=True, connect_timeout=5)
    except Exception as exc:
        return fail(f"migration_check: cannot connect to PostgreSQL: {exc}")
    try:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema_name)))
        up_sql = (MIGRATIONS_DIR / "0001_init.up.sql").read_text(encoding="utf-8")
        down_sql = (MIGRATIONS_DIR / "0001_init.down.sql").read_text(encoding="utf-8")

        with _connect(dsn, schema_name, autocommit=True) as conn:
            _run_script(conn, up_sql)
            tables = [
                row[0]
                for row in conn.execute(
                    """
                    SELECT table_name FROM information_schema.tables
                    WHERE table_schema = current_schema() ORDER BY table_name
                    """
                ).fetchall()
            ]
            if tables != EXPECTED_TABLES:
                return fail(f"migration_check: unexpected tables after up: {tables}")
            print(f"migration up ok: tables={tables}", flush=True)

            columns_by_table: dict[str, list[str]] = {}
            for row in conn.execute(
                """
                SELECT table_name, column_name FROM information_schema.columns
                WHERE table_schema = current_schema()
                ORDER BY table_name, ordinal_position
                """
            ).fetchall():
                columns_by_table.setdefault(row[0], []).append(row[1])
            if columns_by_table != EXPECTED_COLUMNS:
                return fail(
                    f"migration_check: unexpected columns after up: {columns_by_table}"
                )
            print(
                "migration columns ok: "
                + ", ".join(f"{table}={cols}" for table, cols in columns_by_table.items()),
                flush=True,
            )

            constraints = {
                row[0]
                for row in conn.execute(
                    """
                    SELECT c.conname FROM pg_constraint c
                    JOIN pg_namespace n ON n.oid = c.connamespace
                    WHERE n.nspname = current_schema()
                    """
                ).fetchall()
            }
            if constraints != EXPECTED_CONSTRAINTS:
                return fail(f"migration_check: unexpected constraints after up: {sorted(constraints)}")
            print(
                "migration constraints ok: "
                + ", ".join(sorted(constraints)),
                flush=True,
            )

            _run_script(conn, down_sql)
            remaining = [
                row[0]
                for row in conn.execute(
                    """
                    SELECT table_name FROM information_schema.tables
                    WHERE table_schema = current_schema() ORDER BY table_name
                    """
                ).fetchall()
            ]
            if remaining:
                return fail(f"migration_check: tables remain after down: {remaining}")
            print(f"migration down ok: remaining_tables={remaining}", flush=True)
    finally:
        try:
            admin.execute(
                sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(schema_name))
            )
        finally:
            admin.close()

    return pass_("migration_check: empty-schema up/down verified")


if __name__ == "__main__":
    raise SystemExit(main())
