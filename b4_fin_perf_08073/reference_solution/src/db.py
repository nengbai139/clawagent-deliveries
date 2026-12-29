"""数据库连接与事务封装（参考解）。

修复点：
  - after_commit() 把回调登记到连接上，仅在 run_in_transaction() 真正
    COMMIT 成功后才执行；异常回滚时丢弃回调；
  - 复用连接池（每 URL 最多 B4FIN_POOL_SIZE 个空闲连接，默认 16），
    避免高并发下每次都新建连接。
"""
from __future__ import annotations

import os
import re
import sqlite3
import threading

DEFAULT_DATABASE_URL = "postgresql://finlab:finlab@127.0.0.1:55436/fin_perf"
POOL_SIZE = int(os.environ.get("B4FIN_POOL_SIZE", "16"))

_POST_COMMIT_HOOKS: dict[int, list] = {}
_HOOK_LOCK = threading.Lock()
_POOL: dict[str, list] = {}
_POOL_LOCK = threading.Lock()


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


def _acquire(url: str) -> ConnectionWrapper:
    with _POOL_LOCK:
        pool = _POOL.get(url)
        if pool:
            return pool.pop()
    return connect(url)


def _release(url: str, conn: ConnectionWrapper) -> None:
    with _POOL_LOCK:
        pool = _POOL.setdefault(url, [])
        if len(pool) < POOL_SIZE:
            pool.append(conn)
            return
    conn.close()


def get_conn(database_url: str | None = None) -> ConnectionWrapper:
    return _acquire(database_url or globals()["database_url"]())


def after_commit(conn: ConnectionWrapper, callback) -> None:
    """登记事务提交后的回调。"""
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
    url = database_url or globals()["database_url"]()
    conn = _acquire(url)
    conn.begin()
    try:
        result = fn(conn)
        conn.commit()
    except BaseException:
        try:
            conn.rollback()
        finally:
            _discard_post_commit(conn)
            try:
                conn.close()
            except Exception:
                pass
        raise
    else:
        try:
            _run_post_commit(conn)
        finally:
            _release(url, conn)
        return result
