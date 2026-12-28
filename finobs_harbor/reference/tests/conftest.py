"""pytest 公共夹具：每个测试使用独立的 PostgreSQL schema，互不污染。"""

from __future__ import annotations

import importlib.util
import os
import sys
import uuid
from pathlib import Path

import psycopg
import pytest
from psycopg import sql

REFERENCE_DIR = Path(__file__).resolve().parents[1]
HARBOR_ROOT = Path(os.environ.get("FINOBS_HARBOR_ROOT", str(Path(__file__).resolve().parents[2])))

if str(REFERENCE_DIR) not in sys.path:
    sys.path.insert(0, str(REFERENCE_DIR))

from app import config  # noqa: E402

MIGRATIONS_DIR = REFERENCE_DIR / "migrations"
ENV_DIR = HARBOR_ROOT / "env"


def database_url() -> str:
    return os.environ.get("FINOBS_DATABASE_URL") or config.database_url()


@pytest.fixture(scope="session")
def dsn() -> str:
    url = database_url()
    try:
        with psycopg.connect(url, connect_timeout=5):
            pass
    except Exception as exc:  # pragma: no cover - 环境不可用时给出明确提示
        pytest.fail(f"PostgreSQL is not reachable at {url!r}: {exc}")
    return url


@pytest.fixture()
def schema(dsn: str):
    name = f"finobs_test_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(dsn, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(name)))
    try:
        yield name
    finally:
        with psycopg.connect(dsn, autocommit=True) as admin:
            admin.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(name)))


@pytest.fixture()
def temp_schema(dsn: str):
    created: list[str] = []

    def _make(prefix: str = "finobs_tmp") -> str:
        name = f"{prefix}_{uuid.uuid4().hex[:10]}"
        with psycopg.connect(dsn, autocommit=True) as admin:
            admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(name)))
        created.append(name)
        return name

    yield _make
    with psycopg.connect(dsn, autocommit=True) as admin:
        for name in reversed(created):
            admin.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(name)))


def open_connection(dsn: str, schema_name: str, *, autocommit: bool = False) -> psycopg.Connection:
    return psycopg.connect(dsn, autocommit=autocommit, options=f"-c search_path={schema_name}")


@pytest.fixture()
def connect(dsn: str, schema: str):
    def _connect(*, autocommit: bool = False) -> psycopg.Connection:
        return open_connection(dsn, schema, autocommit=autocommit)

    return _connect


@pytest.fixture()
def fresh_schema(connect):
    """空 schema，未执行任何迁移。"""

    def _apply(sql_text: str) -> None:
        with connect(autocommit=True) as conn:
            conn.execute(sql_text)

    return _apply


@pytest.fixture()
def db(connect):
    """已执行 0001_init.up.sql 的测试连接。"""
    up_sql = (MIGRATIONS_DIR / "0001_init.up.sql").read_text(encoding="utf-8")
    with connect(autocommit=True) as setup_conn:
        setup_conn.execute(up_sql)
    conn = connect()
    try:
        yield conn
    finally:
        conn.rollback()
        conn.close()


def _load_seed_module():
    seed_path = ENV_DIR / "seed.py"
    spec = importlib.util.spec_from_file_location("finobs_seed_fixture", seed_path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="session")
def seed_module():
    return _load_seed_module()


def insert_rows(conn: psycopg.Connection, table: str, rows: list[dict]) -> None:
    query = sql.SQL(
        """
        INSERT INTO {} (batch_id, account_no, amount_cents, period, created_at)
        VALUES (%(batch_id)s, %(account_no)s, %(amount_cents)s,
                %(period)s, %(created_at)s)
        """
    ).format(sql.Identifier(table))
    with conn.cursor() as cur:
        cur.executemany(query, rows)


@pytest.fixture()
def insert():
    return insert_rows


@pytest.fixture()
def seeded_db(db, seed_module):
    raw_rows, _ = seed_module.build_raw_rows()
    history_rows = seed_module.build_history_rows()
    insert_rows(db, "ledger_entry", history_rows)
    insert_rows(db, "ledger_raw", raw_rows)
    db.commit()
    return db, raw_rows, history_rows
