"""判分后端：SQLite 同构兜底 + PostgreSQL（Docker 可用时）双后端。

Docker 不可用时（例如构建机无 docker.sock 权限），`--backend sqlite` 用临时 SQLite
文件跑完与 PostgreSQL 相同的 schema / 行为 / 并发判例：参考解在 SQLite 侧用
`BEGIN IMMEDIATE` 取得写事务串行化，PostgreSQL 侧用 `SELECT ... FOR UPDATE` 行锁。
PostgreSQL 后端会为每次判分创建临时数据库并在结束时删除，保证「空库」从零开始。
"""

from __future__ import annotations

import re
import shutil
import sqlite3
import tempfile
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

_COMMENT_RE = re.compile(r"--[^\n]*")


def split_sql_statements(script: str) -> list[str]:
    """把迁移脚本拆成单条语句（迁移脚本不含字符串字面量内的 `;`）。"""
    cleaned = _COMMENT_RE.sub("", script)
    return [part.strip() for part in cleaned.split(";") if part.strip()]


class _BaseBackend:
    kind: str = ""

    def __init__(self, admin_dsn: str | None = None) -> None:
        self._admin_dsn = admin_dsn
        self._raw: Any = None
        self._temp_dir: Path | None = None
        self.api_dsn: str = ""

    def __enter__(self) -> "_BaseBackend":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    # --- 子类实现 ---
    def _setup(self) -> None:
        raise NotImplementedError

    def _teardown(self) -> None:
        raise NotImplementedError

    def _execute_direct(self, statement: str, params: tuple[Any, ...] = ()) -> int:
        raise NotImplementedError

    def _fetch_direct(
        self, statement: str, params: tuple[Any, ...] = ()
    ) -> list[dict[str, Any]]:
        raise NotImplementedError

    # --- 公共 API ---
    def start(self) -> "_BaseBackend":
        self._setup()
        return self

    def close(self) -> None:
        try:
            if self._raw is not None:
                self._raw.close()
                self._raw = None
        finally:
            self._teardown()

    def apply_script(self, script: str, *, transactional: bool = True) -> None:
        statements = split_sql_statements(script)
        if transactional:
            self._execute_direct("BEGIN")
        try:
            for statement in statements:
                self._execute_direct(statement)
        except BaseException:
            if transactional:
                self._execute_direct("ROLLBACK")
            raise
        else:
            if transactional:
                self._execute_direct("COMMIT")

    def apply_file(self, path: Path, *, transactional: bool = True) -> None:
        self.apply_script(Path(path).read_text(encoding="utf-8"), transactional=transactional)

    def execute(self, statement: str, params: tuple[Any, ...] = ()) -> int:
        return self._execute_direct(statement, params)

    def query(self, statement: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        return self._fetch_direct(statement, params)


class SqliteBackend(_BaseBackend):
    kind = "sqlite"

    def _setup(self) -> None:
        self._temp_dir = Path(tempfile.mkdtemp(prefix="harbor-grade-sqlite-"))
        db_path = self._temp_dir / "grade.sqlite3"
        self._raw = sqlite3.connect(str(db_path), timeout=30.0, isolation_level=None)
        self._raw.execute("PRAGMA foreign_keys = ON")
        self._raw.execute("PRAGMA busy_timeout = 30000")
        self._raw.execute("PRAGMA journal_mode = WAL")
        self.api_dsn = "sqlite:///" + str(db_path.resolve())

    def _teardown(self) -> None:
        if self._temp_dir is not None:
            shutil.rmtree(self._temp_dir, ignore_errors=True)
            self._temp_dir = None

    def _execute_direct(self, statement: str, params: tuple[Any, ...] = ()) -> int:
        cursor = self._raw.cursor()
        try:
            cursor.execute(statement, params)
            return cursor.rowcount
        finally:
            cursor.close()

    def _fetch_direct(
        self, statement: str, params: tuple[Any, ...] = ()
    ) -> list[dict[str, Any]]:
        cursor = self._raw.cursor()
        try:
            cursor.execute(statement, params)
            columns = [item[0] for item in cursor.description or ()]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]
        finally:
            cursor.close()


class PostgresBackend(_BaseBackend):
    kind = "postgresql"

    def __init__(self, admin_dsn: str) -> None:
        super().__init__(admin_dsn=admin_dsn)
        if not admin_dsn:
            raise ValueError("PostgreSQL backend requires --dsn (admin DSN with CREATEDB)")
        self._db_name = f"harbor_grade_{uuid.uuid4().hex[:12]}"

    def _setup(self) -> None:
        import psycopg

        admin = psycopg.connect(self._admin_dsn, autocommit=True)
        try:
            admin.execute(f'CREATE DATABASE "{self._db_name}"')
        finally:
            admin.close()
        parts = urlsplit(self._admin_dsn)
        self.api_dsn = urlunsplit(
            (parts.scheme, parts.netloc, "/" + self._db_name, parts.query, parts.fragment)
        )
        self._raw = psycopg.connect(self.api_dsn, autocommit=True)

    def _teardown(self) -> None:
        import psycopg

        try:
            admin = psycopg.connect(self._admin_dsn, autocommit=True)
            try:
                admin.execute(f'DROP DATABASE IF EXISTS "{self._db_name}" WITH (FORCE)')
            finally:
                admin.close()
        except Exception:  # 清理失败不应掩盖判分结果
            pass

    def _adapt(self, statement: str) -> str:
        return statement.replace("?", "%s")

    def _execute_direct(self, statement: str, params: tuple[Any, ...] = ()) -> int:
        cursor = self._raw.cursor()
        try:
            cursor.execute(self._adapt(statement), params)
            return cursor.rowcount
        finally:
            cursor.close()

    def _fetch_direct(
        self, statement: str, params: tuple[Any, ...] = ()
    ) -> list[dict[str, Any]]:
        cursor = self._raw.cursor()
        try:
            cursor.execute(self._adapt(statement), params)
            columns = [item[0] for item in cursor.description or ()]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]
        finally:
            cursor.close()


def make_backend(kind: str, admin_dsn: str | None = None) -> _BaseBackend:
    if kind == "sqlite":
        return SqliteBackend()
    if kind in ("postgres", "postgresql"):
        return PostgresBackend(admin_dsn or "")
    raise ValueError(f"unsupported backend kind: {kind!r}")
