"""统一数据库连接层：PostgreSQL（psycopg2）或内存替身 mock_pg。

两者接口一致（见 mock_pg.py 顶部说明），参考解与判分测试不感知后端差异。
"""

from __future__ import annotations

import threading
from typing import Any, Sequence

from mock_pg import MockPgConnection, split_sql_statements
from solution.config import PipelineSettings


class PgConnection:
    """psycopg2 薄封装，接口对齐 MockPgConnection。"""

    backend_name = "postgres"

    def __init__(self, dsn: str, lock_timeout_ms: int = 5000) -> None:
        import psycopg2  # 延迟导入：mock 后端不需要安装 psycopg2

        self._conn = psycopg2.connect(dsn, connect_timeout=5)
        self._conn.autocommit = False
        self._lock = threading.RLock()
        self.lock_timeout_ms = int(lock_timeout_ms)
        self.history: list[tuple[str, tuple[Any, ...]]] = []

    def execute(self, sql: str, params: Sequence[Any] | None = None) -> int:
        with self._lock:
            self.history.append((sql, tuple(params or ())))
            with self._conn.cursor() as cur:
                cur.execute(sql, tuple(params or ()))
                return cur.rowcount

    def fetchone(self, sql: str, params: Sequence[Any] | None = None) -> tuple[Any, ...] | None:
        with self._lock:
            self.history.append((sql, tuple(params or ())))
            with self._conn.cursor() as cur:
                cur.execute(sql, tuple(params or ()))
                return cur.fetchone()

    def fetchall(self, sql: str, params: Sequence[Any] | None = None) -> list[tuple[Any, ...]]:
        with self._lock:
            self.history.append((sql, tuple(params or ())))
            with self._conn.cursor() as cur:
                cur.execute(sql, tuple(params or ()))
                return cur.fetchall()

    def execute_script(self, script: str) -> int:
        statements = split_sql_statements(script)
        for stmt in statements:
            self.execute(stmt)
        return len(statements)

    def set_lock_timeout_ms(self, ms: int) -> None:
        self.lock_timeout_ms = int(ms)
        self.execute("SELECT set_config('lock_timeout', %s, true)", (f"{int(ms)}ms",))

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        self._conn.close()

    def list_tables(self) -> list[str]:
        rows = self.fetchall(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = current_schema() AND table_type = 'BASE TABLE' "
            "ORDER BY table_name"
        )
        return [row[0] for row in rows]

    def column_types(self, table: str) -> dict[str, str]:
        rows = self.fetchall(
            "SELECT column_name, data_type, numeric_precision, numeric_scale "
            "FROM information_schema.columns "
            "WHERE table_schema = current_schema() AND table_name = %s "
            "ORDER BY ordinal_position",
            (table,),
        )
        out: dict[str, str] = {}
        for name, dtype, precision, scale in rows:
            if dtype == "numeric" and precision is not None:
                out[name] = f"numeric({precision},{scale})"
            else:
                out[name] = str(dtype).lower()
        return out

    def unique_constraints(self, table: str) -> list[tuple[str, ...]]:
        rows = self.fetchall(
            "SELECT c.conname, array_agg(a.attname ORDER BY u.ordinality) "
            "FROM pg_constraint c "
            "JOIN pg_class t ON t.oid = c.conrelid "
            "JOIN pg_namespace n ON n.oid = t.relnamespace "
            "CROSS JOIN LATERAL unnest(c.conkey) WITH ORDINALITY AS u(attnum, ordinality) "
            "JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = u.attnum "
            "WHERE c.contype = 'u' AND n.nspname = current_schema() AND t.relname = %s "
            "GROUP BY c.conname",
            (table,),
        )
        return sorted(tuple(row[1]) for row in rows)

    def count_rows(self, table: str) -> int:
        row = self.fetchone(f"SELECT COUNT(*) FROM {table}")
        return int(row[0]) if row else 0


def connect(settings: PipelineSettings):
    """按配置返回带统一接口的连接。"""
    if settings.backend == "mock":
        return MockPgConnection(lock_timeout_ms=settings.lock_timeout_ms)
    if settings.backend == "postgres":
        return PgConnection(settings.dsn, lock_timeout_ms=settings.lock_timeout_ms)
    raise ValueError(f"unsupported backend: {settings.backend!r}")
