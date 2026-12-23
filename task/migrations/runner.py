"""迁移 runner：在全新空库上执行 up / down，并记录 schema_migrations 版本。

用法：
    python task/migrations/runner.py up --url sqlite+pysqlite:///emr.db [--seed]
    python task/migrations/runner.py down --url sqlite+pysqlite:///emr.db
    python task/migrations/runner.py verify --url sqlite+pysqlite:///emr.db
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from task.config import load_settings  # noqa: E402
from task.db import build_engine  # noqa: E402

MIGRATIONS_DIR = Path(__file__).resolve().parent

# (版本, up 文件, down 文件, 是否属于种子数据)
MIGRATIONS: tuple[tuple[str, str, str, bool], ...] = (
    ("0001", "001_init.sql", "001_init_down.sql", False),
    ("0002", "002_seed.sql", "002_seed_down.sql", True),
)

BUSINESS_TABLES = ("patients", "encounters", "observations")


def _split_statements(sql: str) -> list[str]:
    statements: list[str] = []
    buf: list[str] = []
    for raw_line in sql.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("--"):
            continue
        buf.append(raw_line)
        if line.endswith(";"):
            stmt = "\n".join(buf).strip().rstrip(";").strip()
            if stmt:
                statements.append(stmt)
            buf = []
    tail = "\n".join(buf).strip()
    if tail:
        statements.append(tail)
    return statements


def _exec_sql_file(conn, path: Path) -> int:
    statements = _split_statements(path.read_text(encoding="utf-8"))
    for stmt in statements:
        conn.exec_driver_sql(stmt)
    return len(statements)


def _ensure_version_table(conn) -> None:
    conn.exec_driver_sql(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        "version TEXT PRIMARY KEY, "
        "applied_at TEXT NOT NULL)"
    )


def applied_versions(engine: Engine) -> list[str]:
    insp = inspect(engine)
    if "schema_migrations" not in insp.get_table_names():
        return []
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT version FROM schema_migrations ORDER BY version")
        ).fetchall()
    return [r[0] for r in rows]


def run_up(engine: Engine, seed: bool = True, verbose: bool = False) -> list[str]:
    applied: list[str] = []
    with engine.begin() as conn:
        _ensure_version_table(conn)
        existing = {
            r[0]
            for r in conn.execute(text("SELECT version FROM schema_migrations")).fetchall()
        }
        for version, up_file, _down_file, is_seed in MIGRATIONS:
            if version in existing:
                continue
            if is_seed and not seed:
                continue
            count = _exec_sql_file(conn, MIGRATIONS_DIR / up_file)
            conn.execute(
                text(
                    "INSERT INTO schema_migrations (version, applied_at) "
                    "VALUES (:v, :ts)"
                ),
                {"v": version, "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")},
            )
            applied.append(version)
            if verbose:
                print(f"applied {version} ({up_file}, {count} statements)")
    return applied


def run_down(engine: Engine, verbose: bool = False) -> list[str]:
    reverted: list[str] = []
    insp = inspect(engine)
    if "schema_migrations" not in insp.get_table_names():
        return reverted
    with engine.begin() as conn:
        existing = {
            r[0]
            for r in conn.execute(
                text("SELECT version FROM schema_migrations ORDER BY version DESC")
            ).fetchall()
        }
        for version, _up_file, down_file, _is_seed in reversed(MIGRATIONS):
            if version not in existing:
                continue
            count = _exec_sql_file(conn, MIGRATIONS_DIR / down_file)
            conn.execute(
                text("DELETE FROM schema_migrations WHERE version = :v"), {"v": version}
            )
            reverted.append(version)
            if verbose:
                print(f"reverted {version} ({down_file}, {count} statements)")
        conn.exec_driver_sql("DROP TABLE IF EXISTS schema_migrations")
    return reverted


def verify_roundtrip(database_url: str) -> dict:
    """在给定（应为空）数据库上跑 up(seed) -> down -> up(seed=False) 并核对状态。"""
    engine = build_engine(database_url)
    try:
        initial_tables = sorted(inspect(engine).get_table_names())
        up_applied = run_up(engine, seed=True, verbose=True)
        after_up_tables = sorted(inspect(engine).get_table_names())
        versions_after_up = applied_versions(engine)
        with engine.connect() as conn:
            counts = {
                t: conn.execute(text(f"SELECT COUNT(*) FROM {t}")).scalar_one()
                for t in BUSINESS_TABLES
            }
            if engine.dialect.name == "sqlite":
                bad_fk = conn.execute(text("PRAGMA foreign_key_check")).fetchall()
            else:
                bad_fk = []
            summary_drift = conn.execute(
                text(
                    "SELECT COUNT(*) FROM patients p WHERE p.obs_count <> "
                    "(SELECT COUNT(*) FROM observations o WHERE o.patient_id = p.id)"
                )
            ).scalar_one()
        down_reverted = run_down(engine, verbose=True)
        after_down_tables = sorted(inspect(engine).get_table_names())
        up_again = run_up(engine, seed=False, verbose=True)
        after_reup_tables = sorted(inspect(engine).get_table_names())
        versions_after_reup = applied_versions(engine)
        return {
            "initial_tables": initial_tables,
            "up_applied": up_applied,
            "after_up_tables": after_up_tables,
            "versions_after_up": versions_after_up,
            "row_counts": counts,
            "fk_violations": len(bad_fk),
            "summary_drift_rows": summary_drift,
            "down_reverted": down_reverted,
            "after_down_tables": after_down_tables,
            "up_again": up_again,
            "after_reup_tables": after_reup_tables,
            "versions_after_reup": versions_after_reup,
        }
    finally:
        engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("up", "down", "verify"))
    parser.add_argument("--url", default=None)
    parser.add_argument("--seed", action="store_true", default=True)
    parser.add_argument("--no-seed", dest="seed", action="store_false")
    args = parser.parse_args(argv)

    url = args.url or load_settings().database_url
    if args.command == "verify":
        result = verify_roundtrip(url)
        for key, value in result.items():
            print(f"{key}={value}")
        ok = (
            result["initial_tables"] == []
            and result["versions_after_up"] == ["0001", "0002"]
            and result["fk_violations"] == 0
            and result["summary_drift_rows"] == 0
            and result["after_down_tables"] == []
            and result["up_again"] == ["0001"]
            and result["versions_after_reup"] == ["0001"]
        )
        print(f"MIGRATION_VERIFY={'PASS' if ok else 'FAIL'}")
        return 0 if ok else 1

    engine = build_engine(url)
    try:
        if args.command == "up":
            result = run_up(engine, seed=args.seed, verbose=True)
            print(f"up applied={result} versions={applied_versions(engine)}")
        else:
            result = run_down(engine, verbose=True)
            print(f"down reverted={result} tables={inspect(engine).get_table_names()}")
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
