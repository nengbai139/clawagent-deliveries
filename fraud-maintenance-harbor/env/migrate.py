#!/usr/bin/env python3
"""Apply or roll back the SQL migrations on a SQLite database.

Usage:
    python env/migrate.py --db fraud.db up          # 001 + 002
    python env/migrate.py --db fraud.db --to 1 up   # only 001
    python env/migrate.py --db fraud.db down        # 002.down + 001.down
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
UP_FILES = ("001_init.up.sql", "002_add_audit.up.sql")
DOWN_FILES = ("002_add_audit.down.sql", "001_init.down.sql")


def _apply(conn: sqlite3.Connection, filename: str) -> None:
    path = MIGRATIONS_DIR / filename
    conn.executescript(path.read_text(encoding="utf-8"))
    print(f"applied {path.relative_to(MIGRATIONS_DIR.parent.parent)}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default="fraud.db")
    parser.add_argument("action", choices=("up", "down"))
    parser.add_argument("--to", type=int, choices=(1, 2), default=2)
    args = parser.parse_args(argv)

    conn = sqlite3.connect(args.db)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        if args.action == "up":
            for filename in UP_FILES[: args.to]:
                _apply(conn, filename)
        else:
            if args.to == 2:
                for filename in DOWN_FILES:
                    _apply(conn, filename)
            else:
                _apply(conn, DOWN_FILES[1])
        conn.commit()
    finally:
        conn.close()
    print(f"sqlite_version={sqlite3.sqlite_version} db={args.db} action={args.action} to={args.to}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
