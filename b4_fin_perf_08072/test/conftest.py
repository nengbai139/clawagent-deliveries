"""pytest fixtures：为每个测试提供全新空库 / 已迁移库 / 已灌种子数据的库。"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_TEST_DIR = Path(__file__).resolve().parent
if str(_TEST_DIR) not in sys.path:
    sys.path.insert(0, str(_TEST_DIR))

import config  # noqa: E402
from helpers import (  # noqa: E402
    create_database,
    drop_database,
    migrate_solution,
    seed_bulk_ledger,
    solution_root,
)

_SOLUTION_ROOT = str(solution_root())
if _SOLUTION_ROOT not in sys.path:
    sys.path.insert(0, _SOLUTION_ROOT)


@pytest.fixture
def empty_db():
    """全新空数据库（不执行任何迁移），用于迁移测试。"""
    dbname, dsn = create_database()
    try:
        yield {"name": dbname, "dsn": dsn}
    finally:
        drop_database(dbname)


@pytest.fixture
def migrated_db(empty_db):
    """在全新空库上执行 workspace/参考解迁移链后的数据库。"""
    migrate_solution(empty_db["dsn"])
    yield empty_db


@pytest.fixture(scope="module")
def seeded_db():
    """模块级大表种子库：200 账户 / 默认 1,000,000 条虚构流水。"""
    dbname, dsn = create_database()
    try:
        migrate_solution(dsn)
        seed_bulk_ledger(dsn, config.seed_rows())
        yield {"name": dbname, "dsn": dsn}
    finally:
        drop_database(dbname)