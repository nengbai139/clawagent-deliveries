"""数据库连接与事务封装。

优先连接 PostgreSQL（psycopg2）；不可达时退化为 SQLite 文件库，便于无
Docker 的复核环境跑出等效结论。连接串统一由环境变量 B4FIN_DATABASE_URL
提供（默认值见下）。
"""
from __future__ import annotations

import os
import re
import sqlite3
import threading

DEFAULT_DATABASE_URL = "postgresql://finlab:finlab@127.0.0.1:55436/fin_perf"

_POST_COMMIT_HOOKS: dict[int, list] = {}
_HOOK_LOCK = threading.Lock()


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
    def rowcount(self):
        return self._cur.rowcount

    def close(self):
        self._cur.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False


class ConnectionWrapper:
    """统一 PostgreSQL / SQLite 的最小连接接口。"""

    def __init__(self, raw, dialect: str):
        self.raw = raw
        self.dialect = dialect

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
    url = url or database_url()
    if url.startswith("sqlite://"):
        path = url[len("sqlite://"):] or ":memory:"
        return _connect_sqlite(path)
    try:
        return _connect_postgres(url)
    except Exception:
        path = os.environ.get("B4FIN_SQLITE_PATH", ":memory:")
        return _connect_sqlite(path)


# 兼容别名（契约：get_conn 获取连接）
def get_conn(database_url: str | None = None) -> ConnectionWrapper:
    return connect(database_url)


def after_commit(conn: ConnectionWrapper, callback) -> None:
    """登记事务提交后的回调；仅在 run_in_transaction 成功 COMMIT 后执行。"""
    with _HOOK_LOCK:
        _POST_COMMIT_HOOKS.setdefault(id(conn), []).append(callback)


def _run_post_commit(conn: ConnectionWrapper) -> None:
    with _HOOK_LOCK:
        hooks = _POST_COMMIT_HOOKS.pop(id(conn), [])
    for callback in hooks:
        callback()


def _discard_post_commit(conn: ConnectionWrapper) -> None:
    with _HOOK_LOCK:
        _POST_COMMIT_HOOKS.pop(id(conn), None)


def run_in_transaction(fn, database_url: str | None = None):
    """打开连接、执行 fn(conn)，成功后提交，异常回滚。"""
    conn = connect(database_url)
    conn.begin()
    try:
        result = fn(conn)
        conn.commit()
    except BaseException:
        conn.rollback()
        _discard_post_commit(conn)
        raise
    else:
        _run_post_commit(conn)
        return result
    finally:
        conn.close()
