"""Minimal, dependency-free SQL migration runner for the Harbor environment.

Each SQL file under ``migrations/`` contains two sections:

    -- +migrate Up
    ...
    -- +migrate Down
    ...

``up`` applies files in ascending filename order; ``down`` applies the Down
section in reverse order.  The runner is deliberately independent from the
reference solution: it is part of the task environment and may be used by
solvers, grading tests and checkpoints alike.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
from typing import Iterable

import psycopg2

TASK_ROOT = pathlib.Path(__file__).resolve().parents[1]
MIGRATIONS_DIR = TASK_ROOT / "migrations"
DEFAULT_DSN = "postgresql://harbor:harbor@127.0.0.1:55432/harbor_test"

UP_MARKER = "-- +migrate up"
DOWN_MARKER = "-- +migrate down"


def default_dsn() -> str:
    return os.environ.get("ECOM_DATABASE_URL") or DEFAULT_DSN


def parse_migration(text: str) -> dict[str, str]:
    """Split a migration file into its Up and Down SQL bodies."""
    sections: dict[str, list[str]] = {"up": [], "down": []}
    mode: str | None = None
    for line in text.splitlines():
        marker = line.strip().lower()
        if marker == UP_MARKER:
            mode = "up"
            continue
        if marker == DOWN_MARKER:
            mode = "down"
            continue
        if mode is not None:
            sections[mode].append(line)
    up_sql = "\n".join(sections["up"]).strip()
    down_sql = "\n".join(sections["down"]).strip()
    if not up_sql or not down_sql:
        raise ValueError("migration must contain both '-- +migrate Up' and '-- +migrate Down' sections")
    return {"up": up_sql, "down": down_sql}


def migration_files(directory: pathlib.Path | None = None) -> list[pathlib.Path]:
    root = directory or MIGRATIONS_DIR
    return sorted(root.glob("*.sql"))


def connect(dsn: str | None = None):
    conn = psycopg2.connect(dsn or default_dsn())
    conn.autocommit = False
    return conn


def _apply_section(conn, sql_text: str) -> None:
    with conn.cursor() as cur:
        cur.execute(sql_text)


def migrate_up(dsn: str | None = None, directory: pathlib.Path | None = None) -> list[str]:
    applied: list[str] = []
    conn = connect(dsn)
    try:
        for path in migration_files(directory):
            sections = parse_migration(path.read_text(encoding="utf-8"))
            _apply_section(conn, sections["up"])
            conn.commit()
            applied.append(path.name)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return applied


def migrate_down(dsn: str | None = None, directory: pathlib.Path | None = None) -> list[str]:
    reverted: list[str] = []
    conn = connect(dsn)
    try:
        for path in reversed(migration_files(directory)):
            sections = parse_migration(path.read_text(encoding="utf-8"))
            _apply_section(conn, sections["down"])
            conn.commit()
            reverted.append(path.name)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return reverted


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Apply up/down SQL migrations")
    parser.add_argument("direction", choices=("up", "down"))
    parser.add_argument("--dsn", default=None, help="PostgreSQL DSN (defaults to $ECOM_DATABASE_URL)")
    parser.add_argument("--dir", default=None, help="migration directory (defaults to ./migrations)")
    args = parser.parse_args(list(argv) if argv is not None else None)
    directory = pathlib.Path(args.dir) if args.dir else None
    if args.direction == "up":
        result = migrate_up(args.dsn, directory)
        print(json.dumps({"direction": "up", "applied": result}))
    else:
        result = migrate_down(args.dsn, directory)
        print(json.dumps({"direction": "down", "reverted": result}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
