from __future__ import annotations

import os
from pathlib import Path

import psycopg
import pytest

REFERENCE_DIR = Path(__file__).resolve().parents[1]
MIGRATIONS_DIR = REFERENCE_DIR / "migrations"
HARBOR_ROOT = Path(os.environ.get("FINOBS_HARBOR_ROOT", str(REFERENCE_DIR.parent)))
ENV_INIT_SQL = HARBOR_ROOT / "env" / "init.sql"


def _connect(dsn: str, schema_name: str, *, autocommit: bool = False) -> psycopg.Connection:
    return psycopg.connect(
        dsn, autocommit=autocommit, options=f"-c search_path={schema_name}"
    )


def _run_script(conn: psycopg.Connection, sql_text: str) -> None:
    for statement in sql_text.split(";"):
        cleaned = statement.strip()
        if cleaned:
            conn.execute(cleaned)


def _apply_file(dsn: str, schema_name: str, path: Path) -> None:
    with _connect(dsn, schema_name, autocommit=True) as conn:
        _run_script(conn, path.read_text(encoding="utf-8"))


def _columns(dsn: str, schema_name: str) -> list[tuple]:
    with _connect(dsn, schema_name) as conn:
        return conn.execute(
            """
            SELECT table_name, column_name, data_type, is_nullable, is_identity,
                   column_default
            FROM information_schema.columns
            WHERE table_schema = current_schema()
            ORDER BY table_name, ordinal_position
            """
        ).fetchall()


def _constraints(dsn: str, schema_name: str) -> list[tuple]:
    with _connect(dsn, schema_name) as conn:
        return conn.execute(
            """
            SELECT c.conname, c.contype::text, pg_get_constraintdef(c.oid)
            FROM pg_constraint c
            JOIN pg_namespace n ON n.oid = c.connamespace
            WHERE n.nspname = current_schema()
            ORDER BY c.conname
            """
        ).fetchall()


def _tables(dsn: str, schema_name: str) -> list[str]:
    with _connect(dsn, schema_name) as conn:
        rows = conn.execute(
            """
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = current_schema()
            ORDER BY table_name
            """
        ).fetchall()
        return [row[0] for row in rows]


def test_migration_up_from_empty_creates_expected_schema(dsn, temp_schema):
    schema_name = temp_schema("finobs_mig_up")
    _apply_file(dsn, schema_name, MIGRATIONS_DIR / "0001_init.up.sql")

    assert _tables(dsn, schema_name) == ["ledger_entry", "ledger_raw"]
    columns = _columns(dsn, schema_name)
    ledger_entry_cols = [row[:5] for row in columns if row[0] == "ledger_entry"]
    assert ledger_entry_cols == [
        ("ledger_entry", "entry_id", "bigint", "NO", "YES"),
        ("ledger_entry", "batch_id", "text", "NO", "NO"),
        ("ledger_entry", "account_no", "text", "NO", "NO"),
        ("ledger_entry", "amount_cents", "bigint", "NO", "NO"),
        ("ledger_entry", "period", "text", "NO", "NO"),
        ("ledger_entry", "created_at", "timestamp with time zone", "NO", "NO"),
    ]
    ledger_raw_cols = [row[:5] for row in columns if row[0] == "ledger_raw"]
    assert ledger_raw_cols == [
        ("ledger_raw", "raw_id", "bigint", "NO", "YES"),
        ("ledger_raw", "batch_id", "text", "NO", "NO"),
        ("ledger_raw", "account_no", "text", "NO", "NO"),
        ("ledger_raw", "amount_cents", "bigint", "NO", "NO"),
        ("ledger_raw", "period", "text", "NO", "NO"),
        ("ledger_raw", "created_at", "timestamp with time zone", "NO", "NO"),
    ]
    constraints = {(row[0], row[1]) for row in _constraints(dsn, schema_name)}
    assert constraints == {
        ("ledger_entry_pkey", "p"),
        ("uq_ledger_entry_batch_id", "u"),
        ("ck_ledger_entry_period", "c"),
        ("ledger_raw_pkey", "p"),
        ("ck_ledger_raw_period", "c"),
    }


def test_migration_up_enforces_period_and_batch_unique_constraints(dsn, temp_schema):
    schema_name = temp_schema("finobs_mig_constraints")
    _apply_file(dsn, schema_name, MIGRATIONS_DIR / "0001_init.up.sql")
    with _connect(dsn, schema_name) as conn:
        with pytest.raises(psycopg.errors.CheckViolation) as check_exc:
            conn.execute(
                """
                INSERT INTO ledger_entry
                    (batch_id, account_no, amount_cents, period, created_at)
                VALUES ('B-BAD-PERIOD', 'ACCT-1', 100, '2026-13', now())
                """
            )
        assert check_exc.value.diag.constraint_name == "ck_ledger_entry_period"
        conn.rollback()

        conn.execute(
            """
            INSERT INTO ledger_entry
                (batch_id, account_no, amount_cents, period, created_at)
            VALUES ('B-UNIQUE', 'ACCT-1', 100, '2026-08', now())
            """
        )
        conn.commit()
        with pytest.raises(psycopg.errors.UniqueViolation) as unique_exc:
            conn.execute(
                """
                INSERT INTO ledger_entry
                    (batch_id, account_no, amount_cents, period, created_at)
                VALUES ('B-UNIQUE', 'ACCT-2', 200, '2026-08', now())
                """
            )
        assert unique_exc.value.diag.constraint_name == "uq_ledger_entry_batch_id"
        conn.rollback()

        with pytest.raises(psycopg.errors.CheckViolation) as raw_check:
            conn.execute(
                """
                INSERT INTO ledger_raw
                    (batch_id, account_no, amount_cents, period, created_at)
                VALUES ('B-RAW-BAD', 'ACCT-1', 100, '2026-00', now())
                """
            )
        assert raw_check.value.diag.constraint_name == "ck_ledger_raw_period"
        conn.rollback()


def test_migration_down_drops_tables_and_is_repeatable(dsn, temp_schema):
    schema_name = temp_schema("finobs_mig_down")
    _apply_file(dsn, schema_name, MIGRATIONS_DIR / "0001_init.up.sql")
    assert _tables(dsn, schema_name) == ["ledger_entry", "ledger_raw"]
    _apply_file(dsn, schema_name, MIGRATIONS_DIR / "0001_init.down.sql")
    assert _tables(dsn, schema_name) == []
    # down 必须可重复执行（DROP TABLE IF EXISTS）
    _apply_file(dsn, schema_name, MIGRATIONS_DIR / "0001_init.down.sql")
    assert _tables(dsn, schema_name) == []


def test_migration_schema_matches_env_init_sql(dsn, temp_schema):
    ref_schema = temp_schema("finobs_ref_schema")
    env_schema = temp_schema("finobs_env_schema")
    _apply_file(dsn, ref_schema, MIGRATIONS_DIR / "0001_init.up.sql")
    _apply_file(dsn, env_schema, ENV_INIT_SQL)

    assert _columns(dsn, ref_schema) == _columns(dsn, env_schema)
    assert _constraints(dsn, ref_schema) == _constraints(dsn, env_schema)
    assert _tables(dsn, ref_schema) == _tables(dsn, env_schema)
