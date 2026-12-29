"""数据库连接与事务封装（参考解）。

相比基线修复两点：
1. transaction() 在异常路径 rollback，避免半成品广播或连接停留在事务中；
2. is_unique_violation() 同时识别 PostgreSQL(23505)、SQLite(UNIQUE) 与
   与驱动无关的 UniqueConstraintError。
"""
from __future__ import annotations

import os
import re
import sqlite3
from contextlib import contextmanager

DEFAULT_DATABASE_URL = "postgresql://finlab:finlab@127.0.0.1:55434/fin_evolve"


class UniqueConstraintError(Exception):
    """与具体驱动无关的唯一约束冲突异常（测试/注入用）。"""


def database_url() -> str:
    return os.environ.get("B4FIN_DATABASE_URL", DEFAULT_DATABASE_URL)


class CursorWrapper:
    def __init__(self, raw_cursor, dialect: str):
        self._cur = raw_cursor
        self._dialect = dialect

    def execute(self, sql: str, params=()):
        if self._dialect == "sqlite":
            sql = sql.replace("%s", "?")
            sql = re.sub(r"\s+FOR\s+UPDATE\b", "", sql, flags=re.IGNORECASE)
        self._cur.execute(sql, tuple(params) if params else ())
        return self

    def fetchone(self):
        return self._cur.fetchone()

    def fetchall(self):
        return self._cur.fetchall()

    @property
    def lastrowid(self):
        return self._cur.lastrowid

    @property
    def rowcount(self):
        return self._cur.rowcount

    def close(self):
        self._cur.close()


class ConnectionWrapper:
    """统一 PostgreSQL / SQLite 的最小连接接口。"""

    def __init__(self, raw, dialect: str):
        self.raw = raw
        self.dialect = dialect

    def execute(self, sql: str, params=()):
        return CursorWrapper(self.raw.cursor(), self.dialect).execute(sql, params)

    def cursor(self):
        return CursorWrapper(self.raw.cursor(), self.dialect)

    def begin(self):
        cur = self.raw.cursor()
        cur.execute("BEGIN IMMEDIATE" if self.dialect == "sqlite" else "BEGIN")
        cur.close()

    def commit(self):
        cur = self.raw.cursor()
        cur.execute("COMMIT")
        cur.close()

    def rollback(self):
        cur = self.raw.cursor()
        cur.execute("ROLLBACK")
        cur.close()

    def close(self):
        self.raw.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False


def _connect_sqlite(path: str) -> ConnectionWrapper:
    raw = sqlite3.connect(path, timeout=15.0, isolation_level=None, check_same_thread=False)
    raw.execute("PRAGMA foreign_keys = ON")
    raw.execute("PRAGMA busy_timeout = 15000")
    return ConnectionWrapper(raw, "sqlite")


def _connect_postgres(url: str) -> ConnectionWrapper:
    import psycopg2

    raw = psycopg2.connect(url, connect_timeout=2)
    raw.autocommit = True
    return ConnectionWrapper(raw, "postgresql")


def connect(url: str | None = None) -> ConnectionWrapper:
    """连接数据库：sqlite:// 前缀或 PostgreSQL 不可达时走 SQLite。"""
    url = url or database_url()
    if url.startswith("sqlite://"):
        path = url[len("sqlite://"):] or ":memory:"
        return _connect_sqlite(path)
    try:
        return _connect_postgres(url)
    except Exception:
        path = os.environ.get("B4FIN_SQLITE_PATH", ":memory:")
        return _connect_sqlite(path)


@contextmanager
def transaction(conn: ConnectionWrapper):
    conn.begin()
    try:
        yield conn
    except BaseException:
        conn.rollback()
        raise
    else:
        conn.commit()


def is_unique_violation(exc: BaseException) -> bool:
    if isinstance(exc, UniqueConstraintError):
        return True
    if getattr(exc, "pgcode", None) == "23505":
        return True
    orig = getattr(exc, "orig", None)
    if getattr(orig, "pgcode", None) == "23505":
        return True
    if exc.__class__.__name__ == "UniqueViolation":
        return True
    if isinstance(exc, sqlite3.IntegrityError) and "unique" in str(exc).lower():
        return True
    return False


def close(conn: ConnectionWrapper) -> None:
    conn.close()
