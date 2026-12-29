"""SQLite 访问层。

- 数据库路径由环境变量 ``B5_DB_PATH`` 控制（默认 ``workspace/b5_members.db``）；
- 启动时按文件名顺序执行 ``migrations/*.sql``，并用 ``schema_migrations`` 记录已应用版本；
- 全部使用标准库 sqlite3，无额外 ORM 依赖。
"""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

WORKSPACE_DIR = Path(__file__).resolve().parents[1]
MIGRATIONS_DIR = WORKSPACE_DIR / "migrations"


def get_db_path() -> str:
    return os.environ.get("B5_DB_PATH", str(WORKSPACE_DIR / "b5_members.db"))


def utcnow() -> str:
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def connect() -> sqlite3.Connection:
    path = get_db_path()
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def apply_migrations(conn: sqlite3.Connection) -> list[str]:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version TEXT PRIMARY KEY,
            applied_at TEXT NOT NULL
        )
        """
    )
    applied = {
        row["version"]
        for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
    }
    newly_applied: list[str] = []
    for sql_file in sorted(MIGRATIONS_DIR.glob("*.sql")):
        version = sql_file.stem
        if version in applied:
            continue
        conn.executescript(sql_file.read_text(encoding="utf-8"))
        conn.execute(
            "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
            (version, utcnow()),
        )
        newly_applied.append(version)
    return newly_applied


def init_db() -> list[str]:
    conn = connect()
    try:
        return apply_migrations(conn)
    finally:
        conn.close()


if __name__ == "__main__":
    print("applied:", init_db())
