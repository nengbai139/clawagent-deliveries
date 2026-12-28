"""数据库连接、事务与迁移执行器（初始版本）。

注意：本文件中的迁移解析器只识别 `-- +migrate Up` 段落；`-- +migrate Down`
被忽略，因此 down 迁移不会真正回滚对象，且缺失 Down 段落的迁移不会报错。
这是本题需要修复的缺陷之一（迁移回滚）。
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
    """从环境变量读取连接串；默认值对应 docker-compose.yml 中的本地库。"""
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
    """打开一个新的 PostgreSQL 连接。"""
    conn = psycopg2.connect(dsn or default_dsn())
    conn.autocommit = False
    return conn


@contextmanager
def transaction(conn) -> Iterator:
    """事务上下文：正常退出提交，异常回滚。"""
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def parse_migration(sql_text: str) -> dict[str, str]:
    """解析一个迁移文件，返回 {"up": ..., "down": ...}。

    初始缺陷：忽略 `-- +migrate Down` 段落，down 永远返回空串。
    """
    if UP_MARKER not in sql_text:
        raise MigrationError("migration is missing the '-- +migrate Up' marker")
    up_sql = sql_text.split(UP_MARKER, 1)[1].split(DOWN_MARKER, 1)[0]
    return {"up": up_sql.strip(), "down": ""}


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
    """返回已应用的迁移版本（按版本升序）。"""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT to_regclass('public.schema_migrations') IS NOT NULL"
        )
        exists = cur.fetchone()[0]
        if not exists:
            return []
        cur.execute("SELECT version FROM schema_migrations ORDER BY version")
        return [row[0] for row in cur.fetchall()]


def migrate_up(conn, migrations_dir: str | os.PathLike[str]) -> list[str]:
    """按版本升序执行尚未应用的迁移，返回本次新应用的版本列表。"""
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
        if not sections["up"]:
            raise MigrationError(f"empty Up section in {path.name}")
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
    """回滚最近 `steps` 个已应用迁移，返回被回滚的版本列表。"""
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
                if sections["down"]:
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