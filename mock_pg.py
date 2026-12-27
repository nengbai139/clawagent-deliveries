"""无 PostgreSQL 时的内存替身（SQLite 后端）。

与 `solution/db.py` 的 `PgConnection` 暴露**同一套执行接口**：
`execute / fetchone / fetchall / execute_script / commit / rollback / close /
set_lock_timeout_ms / list_tables / column_types / unique_constraints / history`。

差异（已在 docs/orders/17387.md 注明）：
* `SELECT ... FOR UPDATE` 在 SQLite 无语法 ⇒ 执行前剥离；行锁语义由连接级
  `RLock` 近似（PostgreSQL 后端是真实的 `SELECT ... FOR UPDATE` 行锁）。
* NUMERIC 列在 SQLite 以 NUMERIC affinity 存储 ⇒ 读取时统一经 `Decimal(str(v))`
  归一，精度断言仍按 `NUMERIC(20,4)` 口径比较。
"""

from __future__ import annotations

import re
import sqlite3
import threading
from decimal import Decimal
from typing import Any, Iterable, Sequence


def split_sql_statements(script: str) -> list[str]:
    """把 SQL 脚本拆成单条语句（去掉 `--` 行注释，识别单引号字符串）。"""
    statements: list[str] = []
    buf: list[str] = []
    in_quote = False
    i = 0
    n = len(script)
    while i < n:
        ch = script[i]
        nxt = script[i + 1] if i + 1 < n else ""
        if in_quote:
            buf.append(ch)
            if ch == "'":
                if nxt == "'":
                    buf.append(nxt)
                    i += 2
                    continue
                in_quote = False
            i += 1
            continue
        if ch == "'":
            in_quote = True
            buf.append(ch)
        elif ch == "-" and nxt == "-":
            # 行注释：跳到行尾，换行保留给分词
            while i < n and script[i] != "\n":
                i += 1
            continue
        elif ch == ";":
            stmt = "".join(buf).strip()
            if stmt:
                statements.append(stmt)
            buf = []
        else:
            buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        statements.append(tail)
    return statements


def _translate(sql: str) -> str:
    """把 PostgreSQL 方言的最小差异翻译成 SQLite 可执行形式。"""
    out = re.sub(r"\bFOR\s+UPDATE\b", "", sql, flags=re.IGNORECASE)
    out = re.sub(r"\bNOW\s*\(\s*\)", "CURRENT_TIMESTAMP", out, flags=re.IGNORECASE)
    out = out.replace("%s", "?")
    return out


def _adapt(params: Sequence[Any] | None) -> tuple[Any, ...]:
    if not params:
        return ()
    adapted = []
    for value in params:
        if isinstance(value, Decimal):
            adapted.append(str(value))
        else:
            adapted.append(value)
    return tuple(adapted)


class MockPgConnection:
    """内存 SQLite 连接，接口对齐 PgConnection。"""

    backend_name = "mock"

    def __init__(self, lock_timeout_ms: int = 5000) -> None:
        self._conn = sqlite3.connect(":memory:", check_same_thread=False)
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._lock = threading.RLock()
        self.lock_timeout_ms = int(lock_timeout_ms)
        self.history: list[tuple[str, tuple[Any, ...]]] = []

    # -- 执行接口 -------------------------------------------------------
    def execute(self, sql: str, params: Sequence[Any] | None = None) -> int:
        with self._lock:
            self.history.append((sql, _adapt(params)))
            cur = self._conn.execute(_translate(sql), _adapt(params))
            rowcount = cur.rowcount
            cur.close()
            return rowcount

    def fetchone(self, sql: str, params: Sequence[Any] | None = None) -> tuple[Any, ...] | None:
        with self._lock:
            self.history.append((sql, _adapt(params)))
            cur = self._conn.execute(_translate(sql), _adapt(params))
            row = cur.fetchone()
            cur.close()
            return row

    def fetchall(self, sql: str, params: Sequence[Any] | None = None) -> list[tuple[Any, ...]]:
        with self._lock:
            self.history.append((sql, _adapt(params)))
            cur = self._conn.execute(_translate(sql), _adapt(params))
            rows = cur.fetchall()
            cur.close()
            return rows

    def execute_script(self, script: str) -> int:
        statements = split_sql_statements(script)
        for stmt in statements:
            self.execute(stmt)
        return len(statements)

    def set_lock_timeout_ms(self, ms: int) -> None:
        self.lock_timeout_ms = int(ms)
        self.history.append(("-- SET LOCAL lock_timeout", (f"{int(ms)}ms",)))

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        self._conn.close()

    # -- 自省接口 -------------------------------------------------------
    def list_tables(self) -> list[str]:
        rows = self.fetchall(
            "SELECT name FROM sqlite_master "
            "WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
        return [row[0] for row in rows]

    def column_types(self, table: str) -> dict[str, str]:
        rows = self.fetchall(f"PRAGMA table_info({table})")
        return {row[1]: str(row[2]).lower().replace(" ", "") for row in rows}

    def unique_constraints(self, table: str) -> list[tuple[str, ...]]:
        out: list[tuple[str, ...]] = []
        indexes = self.fetchall(f"PRAGMA index_list({table})")
        for idx in indexes:
            # (seq, name, unique, origin, partial)
            if not int(idx[2]):
                continue
            cols = self.fetchall(f"PRAGMA index_info({idx[1]})")
            ordered = [c[2] for c in sorted(cols, key=lambda r: r[0])]
            out.append(tuple(ordered))
        return sorted(out)

    def count_rows(self, table: str) -> int:
        row = self.fetchone(f"SELECT COUNT(*) FROM {table}")
        return int(row[0]) if row else 0
