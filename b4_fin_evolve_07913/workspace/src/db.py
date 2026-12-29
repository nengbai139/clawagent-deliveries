"""数据库连接与事务封装（基线）。

优先连接 PostgreSQL（psycopg2），连接不可用时退化为 SQLite 文件库，
使判分器在无 Docker / 无 PostgreSQL 的复核环境里仍能跑出等效结论。
连接串统一由环境变量 B4FIN_DATABASE_URL 提供（默认值见下）。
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
    """基线事务封装（缺陷：异常路径未 rollback）。"""
    conn.begin()
    yield conn
    conn.commit()


def is_unique_violation(exc: BaseException) -> bool:
    """基线占位：尚未识别驱动的唯一约束冲突。"""
    return False


def close(conn: ConnectionWrapper) -> None:
    conn.close()
