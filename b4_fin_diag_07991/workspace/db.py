"""数据库连接与 SQL 迁移执行器（订单 17004 · 财务中台故障诊断）。

迁移文件命名：``V<序号>__<名称>.sql`` 与 ``V<序号>__<名称>.down.sql``。
每次迁移整体放在一个事务里执行：任一语句失败则整份迁移回滚，不留半截 schema。
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Iterable

import psycopg2

WORKSPACE_DIR = Path(__file__).resolve().parent
if str(WORKSPACE_DIR) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_DIR))

import config  # noqa: E402

UP_RE = re.compile(r"^V(\d+)__([A-Za-z0-9_]+)\.sql$")
DOWN_RE = re.compile(r"^V(\d+)__([A-Za-z0-9_]+)\.down\.sql$")


class MigrationError(RuntimeError):
    """迁移链在 up 或 down 过程中失败。"""


def connect(settings: config.Settings | None = None, autocommit: bool = False):
    settings = settings or config.load_settings()
    conn = psycopg2.connect(settings.database_url)
    conn.autocommit = autocommit
    return conn


def connect_url(url: str, autocommit: bool = False):
    conn = psycopg2.connect(url)
    conn.autocommit = autocommit
    return conn


def _ensure_migration_table(conn) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
    conn.commit()


def discover_migrations(migrations_dir: Path | str, direction: str = "up") -> list[tuple[int, str, str, Path]]:
    """返回按版本号升序排列的 (num, version, name, path)。"""
    directory = Path(migrations_dir)
    pattern = UP_RE if direction == "up" else DOWN_RE
    found: list[tuple[int, str, str, Path]] = []
    seen: dict[int, Path] = {}
    for path in sorted(directory.glob("V*.sql")):
        match = pattern.match(path.name)
        if not match:
            continue
        num = int(match.group(1))
        if num in seen:
            raise MigrationError(f"重复的迁移版本号 V{num}: {seen[num].name} / {path.name}")
        seen[num] = path
        found.append((num, f"V{num}", match.group(2), path))
    return sorted(found, key=lambda item: item[0])


def applied_versions(conn) -> list[str]:
    _ensure_migration_table(conn)
    with conn.cursor() as cur:
        cur.execute("SELECT version FROM schema_migrations ORDER BY version")
        return [row[0] for row in cur.fetchall()]


def apply_migrations(
    conn,
    migrations_dir: Path | str,
    direction: str = "up",
    stop_at: str | None = None,
) -> list[str]:
    """按版本顺序执行 up 或 down 迁移，返回本次执行的版本列表。

    单个迁移文件在一个事务内执行；失败时回滚并把原始异常包装为 MigrationError。
    """
    if direction not in ("up", "down"):
        raise ValueError("direction must be 'up' or 'down'")
    _ensure_migration_table(conn)
    executed: list[str] = []

    if direction == "up":
        files = discover_migrations(migrations_dir, "up")
        with conn.cursor() as cur:
            cur.execute("SELECT version FROM schema_migrations")
            applied = {row[0] for row in cur.fetchall()}
        for num, version, name, path in files:
            if version in applied:
                continue
            sql = path.read_text(encoding="utf-8")
            try:
                with conn.cursor() as cur:
                    cur.execute(sql)
                    cur.execute(
                        "INSERT INTO schema_migrations(version, name) VALUES (%s, %s)",
                        (version, name),
                    )
                conn.commit()
            except Exception as exc:  # noqa: BLE001
                conn.rollback()
                raise MigrationError(f"up {path.name} failed: {exc}") from exc
            executed.append(version)
            if stop_at and version == stop_at:
                break
        return executed

    with conn.cursor() as cur:
        cur.execute("SELECT version FROM schema_migrations ORDER BY version DESC")
        applied_list = [row[0] for row in cur.fetchall()]
    down_files = {version: path for _, version, _, path in discover_migrations(migrations_dir, "down")}
    for version in applied_list:
        if stop_at and version == stop_at:
            break
        path = down_files.get(version)
        if path is None:
            raise MigrationError(f"down {version} failed: 缺少对应的 .down.sql 回滚脚本")
        sql = path.read_text(encoding="utf-8")
        try:
            with conn.cursor() as cur:
                cur.execute(sql)
                cur.execute("DELETE FROM schema_migrations WHERE version = %s", (version,))
            conn.commit()
        except Exception as exc:  # noqa: BLE001
            conn.rollback()
            raise MigrationError(f"down {path.name} failed: {exc}") from exc
        executed.append(version)
    return executed


def business_tables(conn) -> list[str]:
    """当前 search_path 下除迁移记录表外的用户表。"""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT table_name FROM information_schema.tables
            WHERE table_schema = current_schema()
              AND table_type = 'BASE TABLE'
              AND table_name <> 'schema_migrations'
            ORDER BY table_name
            """
        )
        return [row[0] for row in cur.fetchall()]


def parse_statements(sql: str) -> list[str]:
    """把 SQL 文本按分号拆分（仅用于把脚本变成可读的命令列表，执行仍以整文件事务为准）。"""
    return [part.strip() for part in sql.split(";") if part.strip()]


def iter_migration_sql(migrations_dir: Path | str) -> Iterable[tuple[str, Path]]:
    for _, version, _, path in discover_migrations(migrations_dir, "up"):
        yield version, path
