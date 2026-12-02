"""钉住「生产环境不再由应用自动建表」。

⚠️ **真踩过**（2026-11-25，订单 #2968 合规体检）：`app/main.py` 里原先**无条件**
`create_all(engine)` ⇒ ⇒ 生产建表靠**应用启动的副作用** ⇒ ⇒ 表结构由**模型**
决定、而不是由**迁移**决定 ⇒ ⇒ ① 偏离客户统一技术约定的 Alembic
要求；② 模型改了结构，线上库不会跟着变（迁移链才是真源）。

⇒ ⇒ 现在：生产 ⇒ **不建表**，只校验「迁移跑过了」⇒ 没跑就**报错并说清怎么建**
（fail-closed）；非生产 ⇒ 仍然 `create_all`（本地开发要「一条命令就能跑」）。

⚠️ **后端只有 PostgreSQL 16**（订单 #2982 修订）：每个用例都在**临时 schema**
里跑（同一库 ⇒ 互不干扰 ⇒ 不需要 CREATEDB 权限）⇒ ⇒ 用例真的跑在
PostgreSQL 上 ⇒ ⇒ 「SQLite 冒烟的绿灯」不会再冒充交付证据。
"""

from __future__ import annotations

import pytest
from sqlalchemy import inspect

from app.core.db import require_migrated
from tests.support import postgres

# 连接池参数（**刻意不是本单的候选值**）⇒ 只为了让引擎能建起来
POOL_ENV = {
    "DB_POOL_SIZE": "7",
    "DB_MAX_OVERFLOW": "3",
    "DB_POOL_TIMEOUT_SECONDS": "11",
    "DB_POOL_RECYCLE_SECONDS": "13",
}


def test_require_migrated_accepts_a_migrated_db(database_url: str):
    """迁移跑过的库 ⇒ 校验通过。"""
    with postgres.scratch_schema(database_url) as scratch:
        postgres.run_alembic(database_url, "upgrade", "head", schema=scratch.name)
        require_migrated(scratch.engine())


def test_require_migrated_rejects_an_empty_db(database_url: str):
    """没跑迁移的库 ⇒ 必须报错（fail-closed），且要说清怎么建。"""
    with postgres.scratch_schema(database_url) as scratch:
        engine = scratch.engine()
        with pytest.raises(RuntimeError) as exc:
            require_migrated(engine)
        assert "alembic upgrade head" in str(exc.value)


def test_require_migrated_rejects_a_partially_migrated_db(database_url: str):
    """迁移只跑了一半 ⇒ 必须报错（不能放过缺表的库）。

    ⚠️ **为什么按「第一条迁移」而不是写死 `0001_employees`**：这个仓库是多单累积的
    ⇒ 每单分支的迁移编号不同 ⇒ 写死某个编号 ⇒ 换分支就找不到那条迁移 ⇒
    ⇒ **自动取链条上的第一条**（`alembic history` 的最后一条 = 基线）。
    """
    with postgres.scratch_schema(database_url) as scratch:
        first = postgres.alembic_revisions()[-1]
        postgres.run_alembic(database_url, "upgrade", first, schema=scratch.name)
        with pytest.raises(RuntimeError) as exc:
            require_migrated(scratch.engine())
        assert "alembic upgrade head" in str(exc.value)


def test_prod_app_refuses_to_start_without_migrations(
    database_url: str, monkeypatch
):
    """生产环境 ⇒ 缺表 ⇒ 应用**拒绝启动**（而不是偷偷建表）。"""
    with postgres.scratch_schema(database_url) as scratch:
        monkeypatch.setenv("APP_ENV", "prod")
        monkeypatch.setenv("APP_TOKEN_SECRET", "real-secret-for-test")
        monkeypatch.setenv("APP_DATABASE_URL", database_url)
        # 让连接落到临时 schema（空 schema ⇒ 没有 alembic_version）
        monkeypatch.setenv("PGOPTIONS", f"-c search_path={scratch.name}")
        monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:6399/0")
        for key, value in POOL_ENV.items():
            monkeypatch.setenv(key, value)

        from app.main import create_app

        with pytest.raises(RuntimeError) as exc:
            create_app()
        assert "alembic upgrade head" in str(exc.value)


def test_non_prod_still_auto_creates(database_url: str, monkeypatch):
    """本地 ⇒ 仍然自动建表（本地开发不该被迁移卡住）。"""
    with postgres.scratch_schema(database_url) as scratch:
        monkeypatch.setenv("APP_ENV", "local")
        monkeypatch.setenv("APP_DATABASE_URL", database_url)
        monkeypatch.setenv("PGOPTIONS", f"-c search_path={scratch.name}")
        monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:6399/0")
        for key, value in POOL_ENV.items():
            monkeypatch.setenv(key, value)

        from app.main import create_app

        app = create_app()
        assert app is not None

        names = set(inspect(app.state.engine).get_table_names())
        assert "employees" in names, f"本地应当自动建表，实际有：{sorted(names)}"


def test_app_refuses_to_start_without_a_database_url(monkeypatch):
    """**没配连接串 ⇒ 拒绝启动**（不静默连到别的库、不退回别的数据库）。"""
    monkeypatch.delenv("APP_DATABASE_URL", raising=False)
    monkeypatch.setenv("APP_ENV", "local")
    for key in POOL_ENV:
        monkeypatch.delenv(key, raising=False)

    from app.core.db import build_engine

    with pytest.raises(ValueError) as exc:
        build_engine("")
    assert "APP_DATABASE_URL" in str(exc.value)
