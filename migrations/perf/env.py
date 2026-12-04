"""压测专用 Alembic 环境（独立的迁移链 ⇒ 独立的版本表 ⇒ 与应用链互不干扰）。

⚠️ **连接串只从环境变量 `PERF_DATABASE_URL` 读取**（**不是** `APP_DATABASE_URL`）
⇒ ⇒ 压测迁移永远不可能误连到应用库 ⇒ ⇒ 应用库与压测库可以是两台机器。

⚠️ **版本表放在 `perf` schema 里**（PostgreSQL）⇒ ⇒ 应用链的
`alembic_version`（public schema）与压测链的版本表互不影响。
"""

from __future__ import annotations

import os
import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import engine_from_config, pool, text

# 让项目根目录可 import
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

#: 压测专用 schema（与 `migrations/perf/versions/0001_perf_schema.py` 一致）
PERF_SCHEMA = "perf"


def _database_url() -> str:
    url = os.getenv("PERF_DATABASE_URL")
    if url:
        return url
    return config.get_main_option("sqlalchemy.url")


def run_migrations_offline() -> None:
    context.configure(
        url=_database_url(),
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    section = config.get_section(config.config_ini_section) or {}
    section["sqlalchemy.url"] = _database_url()
    connectable = engine_from_config(
        section, prefix="sqlalchemy.", poolclass=pool.NullPool
    )
    with connectable.connect() as connection:
        is_pg = connection.dialect.name == "postgresql"
        if is_pg:
            # 版本表要建在 perf schema 里 ⇒ schema 必须先存在
            connection.execute(text(f"CREATE SCHEMA IF NOT EXISTS {PERF_SCHEMA}"))
            connection.commit()
        context.configure(
            connection=connection,
            version_table_schema=PERF_SCHEMA if is_pg else None,
            render_as_batch=not is_pg,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
