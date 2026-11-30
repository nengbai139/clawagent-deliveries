"""批量写入 + 读回校验（压测 schema）。

⚠️ **为什么用 PostgreSQL 的 `COPY`**：要落 68.8 万行（互动记录 50 万 + 切片
10 万 + 报名 5 万 …）⇒ 逐行 INSERT 在这个量级会慢到不可接受 ⇒ ⇒ PostgreSQL
走 `COPY ... FROM STDIN`（psycopg3 的 `copy.write_row`）⇒ SQLite（本地兜底）
走 `executemany`。

⚠️ **写完要读回**：哈希是**从库里读回来算的**（不是「生成时算一遍」）⇒ ⇒
哈希证明的是「库里真的躺着这些数据」，而不是「生成器觉得自己生成了什么」。
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone
from typing import Any, Iterable, Iterator

from app.perf.schema import TableSpec


def canonical_value(kind: str, value: Any) -> str:
    """把一个值规范化成**与方言无关**的字符串（⇒ PG 与 SQLite 哈希一致）。

    - uuid：统一成带连字符的小写形式（SQLite 存的是 32 位十六进制）；
    - timestamp：统一成 UTC 的 ISO 字符串（SQLite 不带时区 ⇒ 按 UTC 处理）；
    - bool：`true` / `false`（SQLite 存的是 0/1）；
    - 数字 / 文本：原样（None ⇒ `\\x00`）。
    """
    if value is None:
        return "\x00"
    if kind == "uuid":
        if isinstance(value, uuid.UUID):
            return str(value)
        return str(uuid.UUID(str(value)))
    if kind == "timestamp":
        if isinstance(value, datetime):
            if value.tzinfo is None:
                value = value.replace(tzinfo=timezone.utc)
            else:
                value = value.astimezone(timezone.utc)
            return value.replace(microsecond=0).isoformat()
        return str(value)
    if kind == "bool":
        return "true" if bool(value) else "false"
    if kind in {"int", "bigint"}:
        return str(int(value))
    return str(value)


def canonical_row(spec: TableSpec, row: dict[str, Any]) -> str:
    """一行 ⇒ 规范化字符串（列序固定、字段用 \\x1f 分隔）。"""
    parts = []
    for col in spec.columns:
        parts.append(canonical_value(col.type, row.get(col.name)))
    return "\x1f".join(parts)


def ensure_utc(connection) -> None:
    """把会话时区固定成 UTC（⇒ 任何机器/任何 PG 配置下日期口径一致）。"""
    if connection.dialect.name == "postgresql":
        connection.exec_driver_sql("SET TIME ZONE 'UTC'")


class BulkWriter:
    """按表批量写入（PostgreSQL 走 COPY，SQLite 走 executemany）。"""

    def __init__(self, connection, *, schema: str = "perf") -> None:
        self.connection = connection
        self.dialect = connection.dialect.name
        self.schema = schema
        # SQLite 没有 schema 概念 ⇒ 表名不带前缀
        self.prefix = f"{schema}." if self.dialect == "postgresql" else ""

    def qualified(self, table: str) -> str:
        return f"{self.prefix}{table}"

    def insert(self, spec: TableSpec, rows: list[dict[str, Any]]) -> None:
        """写入一批行（列序 = 规格里的列序）。"""
        if not rows:
            return
        cols = spec.column_names
        collist = ", ".join(cols)
        if self.dialect == "postgresql":
            driver_conn = self.connection.connection.driver_connection
            stmt = f"COPY {self.qualified(spec.name)} ({collist}) FROM STDIN"
            with driver_conn.cursor().copy(stmt) as copy:
                for row in rows:
                    copy.write_row(tuple(row[c] for c in cols))
        else:
            qs = ", ".join("?" for _ in cols)
            sql = (
                f"INSERT INTO {self.qualified(spec.name)} ({collist}) VALUES ({qs})"
            )
            payload = [tuple(row[c] for c in cols) for row in rows]
            self.connection.exec_driver_sql(sql, payload)

    def truncate_all(self, specs: Iterable[TableSpec]) -> None:
        """清空全部压测表（重置的第一步 ⇒ 只碰压测 schema）。"""
        specs = list(specs)
        if self.dialect == "postgresql":
            tables = ", ".join(self.qualified(s.name) for s in specs)
            self.connection.exec_driver_sql(f"TRUNCATE {tables} RESTART IDENTITY CASCADE")
        else:
            for spec in specs:
                self.connection.exec_driver_sql(f"DELETE FROM {self.qualified(spec.name)}")

    def count(self, table: str) -> int:
        return int(
            self.connection.exec_driver_sql(
                f"SELECT count(*) FROM {self.qualified(table)}"
            ).scalar()
        )

    def count_where(self, table: str, where: str) -> int:
        return int(
            self.connection.exec_driver_sql(
                f"SELECT count(*) FROM {self.qualified(table)} WHERE {where}"
            ).scalar()
        )

    def iter_rows(self, spec: TableSpec, *, chunk_size: int = 5000) -> Iterator[dict[str, Any]]:
        """按主键顺序读回整表（流式 ⇒ 内存有界）。"""
        cols = spec.column_names
        collist = ", ".join(cols)
        result = self.connection.exec_driver_sql(
            f"SELECT {collist} FROM {self.qualified(spec.name)} ORDER BY id"
        )
        while True:
            rows = result.fetchmany(chunk_size)
            if not rows:
                break
            for raw in rows:
                yield dict(zip(cols, raw))

    def table_hash(self, spec: TableSpec) -> str:
        """整表的规范化哈希（sha256，读回后逐行算）。"""
        digest = hashlib.sha256()
        for row in self.iter_rows(spec):
            digest.update(canonical_row(spec, row).encode("utf-8"))
            digest.update(b"\n")
        return digest.hexdigest()

    def count_not_like(self, table: str, column: str, patterns: list[str]) -> int:
        """DB 侧的「非替身值」计数（证明**库里**也没有真实格式值）。

        ⚠️ **为什么用参数传模式**（而不是把模式拼进 SQL）：模式里有中文
        （如 `%（虚构）%`）⇒ psycopg3 在「带参数」的查询里会先切分 SQL 文本 ⇒
        中文多字节字符会被切坏 ⇒ ⇒ 模式一律**参数化**传入。
        """
        conditions = " AND ".join(f"{column} NOT LIKE %s" for _ in patterns)
        params = tuple(patterns)
        sql = f"SELECT count(*) FROM {self.qualified(table)} WHERE {conditions}"
        return int(self.connection.exec_driver_sql(sql, params).scalar())
