"""Environment reproducibility / migration chain tests."""
from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

from tests import dbutil

ROOT = dbutil.ROOT

REQUIRED_FILES = (
    "README.md",
    "task/brief.md",
    "task/milestones.md",
    "task/dependency-graph.md",
    "env/schema.sql",
    "env/seed.py",
    "env/migrate.py",
    "env/migrations/001_init.up.sql",
    "env/migrations/001_init.down.sql",
    "env/migrations/002_add_audit.up.sql",
    "env/migrations/002_add_audit.down.sql",
    "solution/scoring_engine.py",
    "tests/grader.py",
    "tests/test_scoring.py",
    "tests/mutation_report.md",
    "audit/model_trial.md",
    "audit/anti_cheat_audit.md",
    "LICENSE.sources.md",
)


def _schema_snapshot(conn: sqlite3.Connection) -> dict:
    tables = [
        row[0]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
    ]
    snapshot = {}
    for table in tables:
        columns = [tuple(row) for row in conn.execute(f"PRAGMA table_info('{table}')")]
        foreign_keys = [
            tuple(row) for row in conn.execute(f"PRAGMA foreign_key_list('{table}')")
        ]
        indexes = [
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'index' AND tbl_name = ? "
                "AND name NOT LIKE 'sqlite_%' ORDER BY name",
                (table,),
            )
        ]
        index_details = {
            index: [tuple(row) for row in conn.execute(f"PRAGMA index_info('{index}')")]
            for index in indexes
        }
        snapshot[table] = {
            "columns": columns,
            "foreign_keys": foreign_keys,
            "indexes": index_details,
        }
    return snapshot


def test_required_deliverables_exist():
    missing = []
    for rel in REQUIRED_FILES:
        path = ROOT / rel
        if not path.exists() or path.stat().st_size == 0:
            missing.append(rel)
    assert not missing, f"missing or empty deliverables: {missing}"


def test_migrations_match_final_schema():
    with dbutil.fresh_db(through=1) as (conn_v1, _):
        tables_v1 = {
            row[0]
            for row in conn_v1.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        assert {"users", "rules", "transactions"} <= tables_v1
        assert "audit_logs" not in tables_v1
        columns_v1 = {
            row[1] for row in conn_v1.execute("PRAGMA table_info('transactions')")
        }
        assert "audit_version" not in columns_v1

    with dbutil.fresh_db(through=2) as (conn_final, _):
        migrated = _schema_snapshot(conn_final)
        assert set(migrated) == {"users", "rules", "transactions", "audit_logs"}
        transaction_columns = [col[1] for col in migrated["transactions"]["columns"]]
        assert "audit_version" in transaction_columns

    with tempfile.TemporaryDirectory() as tmp:
        schema_db = Path(tmp) / "schema.db"
        conn = sqlite3.connect(schema_db)
        try:
            conn.executescript((ROOT / "env" / "schema.sql").read_text(encoding="utf-8"))
            from_schema = _schema_snapshot(conn)
        finally:
            conn.close()

    assert migrated == from_schema


def test_down_migrations_clean_and_empty_db_cli_chain():
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "fresh.db"
        up = subprocess.run(
            [sys.executable, "env/migrate.py", "--db", str(db_path), "up"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        assert up.returncode == 0, up.stderr
        assert "env/migrations/001_init.up.sql" in up.stdout
        assert "env/migrations/002_add_audit.up.sql" in up.stdout
        assert "sqlite_version=" in up.stdout
        conn = sqlite3.connect(db_path)
        try:
            tables = {
                row[0]
                for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
            assert {"users", "rules", "transactions", "audit_logs"} <= tables
        finally:
            conn.close()

        down = subprocess.run(
            [sys.executable, "env/migrate.py", "--db", str(db_path), "down"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        assert down.returncode == 0, down.stderr
        assert "env/migrations/002_add_audit.down.sql" in down.stdout
        assert "env/migrations/001_init.down.sql" in down.stdout
        conn = sqlite3.connect(db_path)
        try:
            remaining = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                )
            }
            assert remaining == set()
        finally:
            conn.close()

        again = subprocess.run(
            [sys.executable, "env/migrate.py", "--db", str(db_path), "up"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        assert again.returncode == 0, again.stderr
        conn = sqlite3.connect(db_path)
        try:
            assert "audit_logs" in {
                row[0]
                for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
        finally:
            conn.close()


def test_seed_reproducible_on_empty_migrated_db():
    with tempfile.TemporaryDirectory() as tmp:
        db1 = Path(tmp) / "a.db"
        db2 = Path(tmp) / "b.db"
        for db_path in (db1, db2):
            migrate = subprocess.run(
                [sys.executable, "env/migrate.py", "--db", str(db_path), "up"],
                cwd=ROOT, capture_output=True, text=True, check=False,
            )
            assert migrate.returncode == 0, migrate.stderr
            seeded = subprocess.run(
                [sys.executable, "env/seed.py", "--db", str(db_path),
                 "--seed", "202608122", "--users", "40", "--transactions", "400"],
                cwd=ROOT, capture_output=True, text=True, check=False,
            )
            assert seeded.returncode == 0, seeded.stderr
            summary = json.loads(seeded.stdout.strip().splitlines()[-1])
            assert summary["users"] == 40
            assert summary["rules"] == 8
            assert summary["active_rules"] == 7
            assert summary["transactions"] == 400
            assert summary["p95_amount_cents"] > 0
            assert summary["pending_transactions"] > 0

        def dump(db_path):
            conn = dbutil.connect(db_path)
            try:
                return {
                    table: [tuple(row) for row in conn.execute(f"SELECT * FROM {table}")]
                    for table in ("users", "rules", "transactions")
                }
            finally:
                conn.close()

        dump_a = dump(db1)
        dump_b = dump(db2)
        assert dump_a == dump_b
        assert len(dump_a["users"]) == 40
        assert len(dump_a["rules"]) == 8
        assert len(dump_a["transactions"]) == 400

        conn = dbutil.connect(db1)
        try:
            assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        finally:
            conn.close()

        # Re-running seed resets, never duplicates rows.
        reseeded = subprocess.run(
            [sys.executable, "env/seed.py", "--db", str(db1), "--seed", "202608122"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        assert reseeded.returncode == 0, reseeded.stderr
        assert dump(db1) == dump_a
