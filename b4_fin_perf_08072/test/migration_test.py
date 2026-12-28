"""迁移链判分测试：全新空库 up -> down -> up、索引回滚与缺失 Down 段校验。"""

from __future__ import annotations

import psycopg2
import pytest

import config
from helpers import solution_root


def _connect(dsn: str):
    return psycopg2.connect(dsn)


def _migrations_dir():
    return solution_root() / "migrations"


def _index_exists(conn, name: str) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT EXISTS ("
            "  SELECT 1 FROM pg_indexes "
            "  WHERE schemaname = 'public' AND indexname = %s"
            ")",
            (name,),
        )
        return bool(cur.fetchone()[0])


def _table_exists(conn, name: str) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT to_regclass(%s) IS NOT NULL",
            (f"public.{name}",),
        )
        return bool(cur.fetchone()[0])


def test_migration_fresh_empty_db_up_down_up_cycle_succeeds(empty_db):
    import src.db as db

    conn = _connect(empty_db["dsn"])
    try:
        assert _table_exists(conn, "ledger_entries") is False
        applied = db.migrate_up(conn, _migrations_dir())
        assert applied == ["V1", "V2"]
        assert db.current_versions(conn) == ["V1", "V2"]
        assert _table_exists(conn, "ledger_entries") is True
        assert _index_exists(conn, config.index_name()) is True

        rolled = db.migrate_down(conn, _migrations_dir(), steps=2)
        assert rolled == ["V2", "V1"]
        assert db.current_versions(conn) == []
        assert _table_exists(conn, "ledger_entries") is False

        reapplied = db.migrate_up(conn, _migrations_dir())
        assert reapplied == ["V1", "V2"]
        assert db.current_versions(conn) == ["V1", "V2"]
        assert _table_exists(conn, "ledger_entries") is True
        assert _index_exists(conn, config.index_name()) is True
    finally:
        conn.close()


def test_migration_down_drops_v2_index_and_version(migrated_db):
    import src.db as db

    conn = _connect(migrated_db["dsn"])
    try:
        assert _index_exists(conn, config.index_name()) is True
        rolled = db.migrate_down(conn, _migrations_dir(), steps=1)
        assert rolled == ["V2"]
        assert db.current_versions(conn) == ["V1"]
        assert _index_exists(conn, config.index_name()) is False
        assert _table_exists(conn, "ledger_entries") is True

        applied = db.migrate_up(conn, _migrations_dir())
        assert applied == ["V2"]
        assert _index_exists(conn, config.index_name()) is True
        assert db.current_versions(conn) == ["V1", "V2"]
    finally:
        conn.close()


def test_migration_missing_or_empty_down_section_rejected():
    import src.db as db

    missing_down = "-- +migrate Up\nCREATE TABLE demo_tmp (id INT);\n"
    with pytest.raises(db.MigrationError):
        db.parse_migration(missing_down)

    empty_down = (
        "-- +migrate Up\nCREATE TABLE demo_tmp (id INT);\n"
        "-- +migrate Down\n"
    )
    with pytest.raises(db.MigrationError):
        db.parse_migration(empty_down)

    valid = (
        "-- +migrate Up\nCREATE TABLE demo_tmp (id INT);\n"
        "-- +migrate Down\nDROP TABLE demo_tmp;\n"
    )
    parsed = db.parse_migration(valid)
    assert "CREATE TABLE" in parsed["up"]
    assert "DROP TABLE" in parsed["down"]


def test_migration_repeated_up_down_cycles_keep_versions_consistent(migrated_db):
    import src.db as db

    conn = _connect(migrated_db["dsn"])
    try:
        for _ in range(2):
            assert db.migrate_down(conn, _migrations_dir(), steps=1) == ["V2"]
            assert db.current_versions(conn) == ["V1"]
            assert _index_exists(conn, config.index_name()) is False
            assert db.migrate_up(conn, _migrations_dir()) == ["V2"]
            assert db.current_versions(conn) == ["V1", "V2"]
            assert _index_exists(conn, config.index_name()) is True
        assert db.migrate_up(conn, _migrations_dir()) == []
        assert db.current_versions(conn) == ["V1", "V2"]
    finally:
        conn.close()