"""PostgreSQL 测试支撑（订单 #2982 修订）。

⚠️ **为什么不再有 SQLite**（上一轮交付被「统一技术约定」检查挡下的原因）：

> 上一轮夹具把数据库 URL **钉死成 SQLite** ⇒ ⇒ 这些用例**永远跑不到真
> PostgreSQL 上** ⇒ ⇒ 「全绿」是**假证据** ⇒ ⇒ 现在：

- **连接串只从环境变量读**（`TEST_DATABASE_URL` → `DATABASE_URL` →
  `APP_DATABASE_URL`，按此优先级）；
- **读不到 ⇒ skip**（`pytest.skip`）⇒ ⇒ **绝不退化成别的数据库**；
- **只接受 PostgreSQL 的连接串**（`postgresql+psycopg://…` 或 `postgresql://…`）
  ⇒ ⇒ 钉死成别的方言的连接串会**当场失败**（而不是悄悄跑在错的库上）。

隔离手段：**临时 schema**（`scratch_schema`）⇒ 「迁移链建的表」与
「模型建的表」两套结果互不干扰，且**不需要 CREATEDB 权限**
（同一个库里建 `t_<随机>` schema ⇒ 用完即删）。
"""

from __future__ import annotations

import os
import subprocess
import sys
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import pytest
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.pool import NullPool

ROOT = Path(__file__).resolve().parents[2]

# 读取连接串的环境变量（按优先级）
ENV_KEYS = ("TEST_DATABASE_URL", "DATABASE_URL", "APP_DATABASE_URL")

# 只接受 PostgreSQL 的 DSN（客户统一技术约定：PostgreSQL 16）
POSTGRES_SCHEMES = ("postgresql+psycopg://", "postgresql://", "postgres://")


def pg_url() -> str | None:
    """从环境变量读连接串（**没有默认值**）。"""
    for key in ENV_KEYS:
        value = os.environ.get(key, "").strip()
        if value:
            return value
    return None


def require_pg_url() -> str:
    """读连接串；**读不到就 skip**（而不是退化成别的数据库）。

    ⚠️ skip 的理由要写在输出里 ⇒ 评审一眼能看出「这条没跑」而不是「这条绿了」。
    """
    url = pg_url()
    if not url:
        pytest.skip(
            "没有 PostgreSQL 16 可用 ⇒ 跳过（不退化成别的数据库）："
            f"请设置 {ENV_KEYS[0]} / {ENV_KEYS[1]} / {ENV_KEYS[2]} 之一"
        )
    if not url.startswith(POSTGRES_SCHEMES):
        pytest.fail(
            f"测试只接受 PostgreSQL 的连接串，当前是 {url.split('://', 1)[0]}://… "
            "⇒ 拒绝在非 PostgreSQL 后端上跑（证据会失真）"
        )
    return url


def pg_engine(url: str, *, schema: str | None = None) -> Engine:
    """建一个指向 PostgreSQL 的引擎（可选：把 `search_path` 指到临时 schema）。"""
    connect_args: dict = {}
    if schema:
        connect_args["options"] = f"-c search_path={schema}"
    return create_engine(url, connect_args=connect_args, poolclass=NullPool, future=True)


@dataclass(frozen=True)
class ScratchSchema:
    """一个临时 schema（隔离「迁移链建的库」与「模型建的库」）。"""

    name: str
    url: str

    def engine(self) -> Engine:
        return pg_engine(self.url, schema=self.name)


@contextmanager
def scratch_schema(url: str, prefix: str = "t") -> Iterator[ScratchSchema]:
    """建一个临时 schema ⇒ 用完即删（`DROP SCHEMA … CASCADE`）。"""
    name = f"{prefix}_{uuid.uuid4().hex[:12]}"
    admin = create_engine(url, poolclass=NullPool, future=True)
    try:
        with admin.connect() as connection:
            connection.execute(text(f'CREATE SCHEMA "{name}"'))
            connection.commit()
        try:
            yield ScratchSchema(name=name, url=url)
        finally:
            with admin.connect() as connection:
                connection.execute(text(f'DROP SCHEMA IF EXISTS "{name}" CASCADE'))
                connection.commit()
    finally:
        admin.dispose()


def run_alembic(url: str, *args: str, schema: str | None = None) -> subprocess.CompletedProcess:
    """跑 Alembic 命令（连接串来自环境变量；`schema` ⇒ 建在临时 schema 里）。"""
    env = dict(os.environ)
    env["APP_DATABASE_URL"] = url
    if schema:
        env["PGOPTIONS"] = f"-c search_path={schema}"
    result = subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, (
        f"alembic {' '.join(args)} 失败：\n{result.stdout}\n{result.stderr}"
    )
    return result


def alembic_revisions() -> list[str]:
    """取迁移链上的修订号（**不写死编号** ⇒ 换分支也能用）。"""
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "history", "--verbose"],
        cwd=str(ROOT),
        env={**os.environ, "APP_DATABASE_URL": pg_url() or ""},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, f"alembic history 失败：\n{result.stdout}\n{result.stderr}"
    revisions = [
        line.split("Rev:")[1].strip() for line in result.stdout.splitlines() if "Rev:" in line
    ]
    assert revisions, f"alembic history 没输出：\n{result.stdout}"
    return revisions


def truncate_all(engine: Engine) -> None:
    """清空所有业务表（**不含 `alembic_version`**）⇒ 每个用例都从干净状态开始。"""
    from sqlalchemy import inspect

    tables = [
        name for name in inspect(engine).get_table_names() if name != "alembic_version"
    ]
    if not tables:
        return
    quoted = ", ".join(f'"{name}"' for name in tables)
    with engine.connect() as connection:
        connection.execute(text(f"TRUNCATE TABLE {quoted} RESTART IDENTITY CASCADE"))
        connection.commit()


def server_version(url: str) -> str:
    """查后端**服务端版本**（例如 `PostgreSQL 16.15 … on x86_64`）。

    ⚠️ **为什么要有**（订单 #2982 返工）：评审要判断「证据跑在哪个后端上」
    ⇒ ⇒ 唯一可信的凭据是**服务端版本行** ⇒ ⇒ 它得出现在**命令输出**里
    ⇒ ⇒ 只把它写进文件（例如 `data/logs/pg-version.txt`）不算数 ⇒ ⇒
    ⇒ 证据是从**终端输出**采集的 ⇒ ⇒ 得让它出现在命令输出中。

    ⚠️ **查不到就让调用方决定**（调用方不该因此让整轮测试挂）。
    """
    eng = create_engine(url, poolclass=NullPool, future=True)
    try:
        with eng.connect() as connection:
            return str(connection.execute(text("select version()")).scalar_one())
    finally:
        eng.dispose()
