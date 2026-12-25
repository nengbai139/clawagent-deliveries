"""Shared fixtures for the Harbor e-commerce evolution grading tests."""
from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path
from typing import Iterator

import psycopg2
import pytest

TASK_ROOT = Path(__file__).resolve().parents[1]
# Mutation testing can point HARBOR_SOLUTION_DIR at a mutant copy; conftest
# runs before test modules, so inserting here makes `import solution` resolve
# to that copy while the unmodified repository remains the default.
_SOLUTION_ROOT = os.environ.get("HARBOR_SOLUTION_DIR") or str(TASK_ROOT)
_SOLUTION_ROOT = str(Path(_SOLUTION_ROOT).resolve())
if _SOLUTION_ROOT in sys.path:
    sys.path.remove(_SOLUTION_ROOT)
sys.path.insert(0, _SOLUTION_ROOT)
if str(TASK_ROOT) in sys.path:
    sys.path.remove(str(TASK_ROOT))
sys.path.append(str(TASK_ROOT))

DEFAULT_DSN = "postgresql://harbor:harbor@127.0.0.1:55432/harbor_test"


def base_dsn() -> str:
    return (
        os.environ.get("ECOM_DATABASE_URL")
        or os.environ.get("TEST_DATABASE_URL")
        or DEFAULT_DSN
    )


def dsn_for_schema(schema: str, base: str | None = None) -> str:
    """Return a DSN whose connection gets ``search_path = schema``."""
    raw = base or base_dsn()
    separator = "&" if "?" in raw else "?"
    return f"{raw}{separator}options=-c%20search_path%3D{schema}"


def connect(dsn: str):
    conn = psycopg2.connect(dsn)
    conn.autocommit = False
    return conn


def require_solution_package():
    """Fail the calling test when the candidate ``solution`` package is absent.

    Called at the start of each test body (not as a fixture) so an empty
    submission reports every test as FAILED rather than as setup ERROR.
    """
    try:
        import solution.app  # noqa: F401
        import solution.config  # noqa: F401
        import solution.db  # noqa: F401
        import solution.inventory  # noqa: F401
        import solution.ledger  # noqa: F401
    except Exception as exc:  # pragma: no cover - exercised by empty-submission check
        pytest.fail(f"solution package not implemented or not importable: {exc!r}")


@pytest.fixture
def empty_db() -> Iterator[dict]:
    schema = "t_" + uuid.uuid4().hex[:16]
    admin = psycopg2.connect(base_dsn())
    admin.autocommit = True
    try:
        with admin.cursor() as cur:
            cur.execute(f'CREATE SCHEMA "{schema}"')
        yield {"schema": schema, "dsn": dsn_for_schema(schema)}
    finally:
        try:
            with admin.cursor() as cur:
                cur.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        finally:
            admin.close()


@pytest.fixture
def migrated_db(empty_db: dict) -> dict:
    from tools import migrate

    applied = migrate.migrate_up(empty_db["dsn"])
    return {**empty_db, "applied": applied}


@pytest.fixture
def seeded_db(migrated_db: dict) -> dict:
    from seed import seed_database

    counts = seed_database(migrated_db["dsn"])
    return {**migrated_db, "seed_counts": counts}


def fetch_all(dsn: str, query: str, params: tuple = ()):
    conn = connect(dsn)
    try:
        with conn.cursor() as cur:
            if params:
                cur.execute(query, params)
            else:
                cur.execute(query)
            return cur.fetchall()
    finally:
        conn.close()


def fetch_one(dsn: str, query: str, params: tuple = ()):
    rows = fetch_all(dsn, query, params)
    return rows[0] if rows else None


def execute(dsn: str, query: str, params: tuple = ()) -> None:
    conn = connect(dsn)
    try:
        with conn.cursor() as cur:
            if params:
                cur.execute(query, params)
            else:
                cur.execute(query)
        conn.commit()
    finally:
        conn.close()
