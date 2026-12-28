"""数据库连接、事务与迁移执行器（参考解）。

修复点：`parse_migration()` 同时解析 `-- +migrate Up` / `-- +migrate Down`；
任一段缺失或为空都抛出 MigrationError；`migrate_down()` 执行真正的回滚 SQL。
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import psycopg2


class MigrationError(RuntimeError):
    """迁移文件格式或执行失败。"""


UP_MARKER = "-- +migrate Up"
DOWN_MARKER = "-- +migrate Down"


def default_dsn() -> str:
    explicit = os.environ.get("FIN_DB_DSN")
    if explicit:
        return explicit
    host = os.environ.get("PGHOST", "127.0.0.1")
    port = os.environ.get("PGPORT", "5432")
    user = os.environ.get("PGUSER", "finance")
    password = os.environ.get("PGPASSWORD", "finance")
    dbname = os.environ.get("PGDATABASE", "finance")
    return f"host={host} port={port} user={user} password={password} dbname={dbname}"


def connect(dsn: str | None = None):
    conn = psycopg2.connect(dsn or default_dsn())
    conn.autocommit = False
    return conn


@contextmanager
def transaction(conn) -> Iterator:
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def parse_migration(sql_text: str) -> dict[str, str]:
    """解析迁移文件，强制要求 Up 与 Down 两段均存在且非空。"""
    if UP_MARKER not in sql_text:
        raise MigrationError("migration is missing the '-- +migrate Up' marker")
    after_up = sql_text.split(UP_MARKER, 1)[1]
    if DOWN_MARKER not in after_up:
        raise MigrationError("migration is missing the '-- +migrate Down' section")
    up_sql, down_sql = after_up.split(DOWN_MARKER, 1)
    if not up_sql.strip():
        raise MigrationError("migration has an empty Up section")
    if not down_sql.strip():
        raise MigrationError("migration has an empty Down section")
    return {"up": up_sql.strip(), "down": down_sql.strip()}


def migration_files(migrations_dir: str | os.PathLike[str]) -> list[Path]:
    directory = Path(migrations_dir)
    if not directory.is_dir():
        raise MigrationError(f"migrations directory not found: {directory}")
    files = sorted(directory.glob("V*__*.sql"))
    if not files:
        raise MigrationError(f"no migration files found in {directory}")
    return files


def _version_of(path: Path) -> str:
    return path.name.split("__", 1)[0]


def _ensure_version_table(cur) -> None:
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version    TEXT PRIMARY KEY,
            applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )


def current_versions(conn) -> list[str]:
    with conn.cursor() as cur:
        cur.execute("SELECT to_regclass('public.schema_migrations') IS NOT NULL")
        exists = cur.fetchone()[0]
        if not exists:
            return []
        cur.execute("SELECT version FROM schema_migrations ORDER BY version")
        return [row[0] for row in cur.fetchall()]


def migrate_up(conn, migrations_dir: str | os.PathLike[str]) -> list[str]:
    files = migration_files(migrations_dir)
    applied_new: list[str] = []
    with conn.cursor() as cur:
        _ensure_version_table(cur)
    conn.commit()
    already = set(current_versions(conn))
    for path in files:
        version = _version_of(path)
        if version in already:
            continue
        sections = parse_migration(path.read_text(encoding="utf-8"))
        try:
            with conn.cursor() as cur:
                cur.execute(sections["up"])
                cur.execute(
                    "INSERT INTO schema_migrations (version) VALUES (%s)",
                    (version,),
                )
            conn.commit()
        except Exception as exc:
            conn.rollback()
            raise MigrationError(f"failed to apply {path.name}: {exc}") from exc
        applied_new.append(version)
    return applied_new


def migrate_down(
    conn, migrations_dir: str | os.PathLike[str], steps: int = 1
) -> list[str]:
    if steps < 0:
        raise ValueError("steps must be >= 0")
    with conn.cursor() as cur:
        cur.execute("SELECT to_regclass('public.schema_migrations') IS NOT NULL")
        exists = cur.fetchone()[0]
        if not exists:
            return []
        cur.execute(
            "SELECT version FROM schema_migrations ORDER BY version DESC LIMIT %s",
            (steps,),
        )
        versions = [row[0] for row in cur.fetchall()]
    files = {_version_of(p): p for p in migration_files(migrations_dir)}
    rolled_back: list[str] = []
    for version in versions:
        path = files.get(version)
        if path is None:
            raise MigrationError(f"missing migration file for version {version}")
        sections = parse_migration(path.read_text(encoding="utf-8"))
        try:
            with conn.cursor() as cur:
                cur.execute(sections["down"])
                cur.execute(
                    "DELETE FROM schema_migrations WHERE version = %s", (version,)
                )
            conn.commit()
        except Exception as exc:
            conn.rollback()
            raise MigrationError(f"failed to roll back {path.name}: {exc}") from exc
        rolled_back.append(version)
    return rolled_back