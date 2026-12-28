"""数据库连接与事务封装：同一套 SQL（`?` 占位符）同时支持 SQLite 与 PostgreSQL。

- SQLite：`isolation_level=None`（autocommit），写事务显式 `BEGIN IMMEDIATE`
  取得写锁，等价于串行化写入。
- PostgreSQL：autocommit 连接上显式 `BEGIN/COMMIT/ROLLBACK`，行锁由调用方的
  `SELECT ... FOR UPDATE` 提供。
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import Any, Iterator, Sequence

from .errors import ValidationError


class Transaction:
    """事务内的执行句柄；所有 SQL 走参数化查询，禁止字符串拼接入参。"""

    def __init__(self, raw: Any, dialect: str) -> None:
        self._raw = raw
        self._dialect = dialect

    def _sql(self, query: str) -> str:
        return query.replace("?", "%s") if self._dialect == "postgresql" else query

    def execute(self, query: str, params: Sequence[Any] = ()) -> int:
        cursor = self._raw.cursor()
        try:
            cursor.execute(self._sql(query), tuple(params))
            return cursor.rowcount
        finally:
            cursor.close()

    def fetchall(self, query: str, params: Sequence[Any] = ()) -> list[dict[str, Any]]:
        cursor = self._raw.cursor()
        try:
            cursor.execute(self._sql(query), tuple(params))
            columns = [item[0] for item in cursor.description or ()]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]
        finally:
            cursor.close()

    def fetchone(self, query: str, params: Sequence[Any] = ()) -> dict[str, Any] | None:
        rows = self.fetchall(query, params)
        return rows[0] if rows else None


class Database:
    """连接包装；`transaction(write=True)` 是唯一推荐的事务入口。"""

    def __init__(self, raw: Any, dialect: str) -> None:
        if dialect not in ("sqlite", "postgresql"):
            raise ValueError(f"unsupported dialect: {dialect!r}")
        self._raw = raw
        self.dialect = dialect

    @contextmanager
    def transaction(self, *, write: bool = True) -> Iterator[Transaction]:
        begin_sql = "BEGIN IMMEDIATE" if (self.dialect == "sqlite" and write) else "BEGIN"
        self._raw.execute(begin_sql)
        tx = Transaction(self._raw, self.dialect)
        try:
            yield tx
        except BaseException:
            self._raw.execute("ROLLBACK")
            raise
        else:
            self._raw.execute("COMMIT")

    def close(self) -> None:
        self._raw.close()

    def __enter__(self) -> "Database":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()


def _sqlite_path(dsn: str) -> str:
    if dsn.startswith("sqlite:///"):
        return dsn[len("sqlite:///") :]
    if dsn.startswith("sqlite://"):
        return dsn[len("sqlite://") :]
    if dsn == ":memory:" or dsn.endswith(".db") or "/" in dsn or dsn.endswith(".sqlite3"):
        return dsn
    raise ValidationError(f"unrecognized database target: {dsn!r}")


def connect(dsn: str) -> Database:
    """按 DSN 建立连接：`sqlite:///path`、`:memory:` 或 `postgresql://...`。"""
    if not isinstance(dsn, str) or not dsn.strip():
        raise ValidationError("dsn must be a non-empty string")
    if dsn.startswith(("postgresql://", "postgres://")):
        import psycopg  # 仅在 PostgreSQL 后端导入

        raw = psycopg.connect(dsn, autocommit=True)
        return Database(raw, "postgresql")
    path = _sqlite_path(dsn)
    raw = sqlite3.connect(path, timeout=30.0, isolation_level=None, check_same_thread=False)
    raw.execute("PRAGMA foreign_keys = ON")
    raw.execute("PRAGMA busy_timeout = 30000")
    if path != ":memory:":
        raw.execute("PRAGMA journal_mode = WAL")
    return Database(raw, "sqlite")
