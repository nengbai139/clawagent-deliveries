"""CRM 互动列表的 pytest 夹具。

- 数据库：**PostgreSQL 16** ⇒ 连接串**只从环境变量读**
  （`DATABASE_URL`，兼容 `APP_DATABASE_URL`）⇒ ⇒ **不把库钉死成 SQLite**；
- 表由 **Alembic 迁移链**建出（session 级跑一次 `alembic upgrade head`）
  ⇒ ⇒ 不用 `create_all` 顶替（`alembic_version` 表存在才算迁移跑过）；
- IAM：`MockIam`（org_id 不接客户端传参）。

⚠️ **为什么要在 import app.main 之前摘掉 APP_DATABASE_URL / APP_ENV**：
`app/main.py` 在 import 时就会 `create_app()`（按 `APP_DATABASE_URL` 建引擎
+ 建表）⇒ 若测试进程带着 `APP_DATABASE_URL`，它会在迁移之前往真库里
`create_all` ⇒ 迁移链再跑就会撞「relation already exists」。测试用的库只由
`DATABASE_URL` 决定。
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import fakeredis
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

# ⚠️ 必须在 import app.main 之前摘掉（见模块 docstring）。
_TEST_DATABASE_URL = os.getenv("DATABASE_URL") or os.getenv("APP_DATABASE_URL")
os.environ.pop("APP_DATABASE_URL", None)
os.environ.pop("APP_ENV", None)

from app.core.config import Settings  # noqa: E402
from app.core.db import build_engine  # noqa: E402
from app.crm.iam import MockIam  # noqa: E402
from app.main import create_app  # noqa: E402

from tests.crm.factories import DEFAULT_ORG, DEFAULT_USER  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="session")
def database_url() -> str:
    url = _TEST_DATABASE_URL
    if not url:
        pytest.fail(
            "必须设置 DATABASE_URL（例："
            "postgresql+psycopg://app:app@127.0.0.1:55432/member_space_2844）"
            "——测试不再用 SQLite（钉死 SQLite ⇒ 用例跑不到真后端上）"
        )
    return url


@pytest.fixture(scope="session")
def migrated_database(database_url: str) -> str:
    """跑 `alembic upgrade head`（表由迁移链建出）并校验版本表。"""
    env = dict(os.environ)
    env["APP_DATABASE_URL"] = database_url
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, (
        f"alembic upgrade head 失败：\n{result.stdout}\n{result.stderr}"
    )
    engine = build_engine(database_url)
    with engine.connect() as conn:
        version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
    assert version, "alembic_version 表为空 ⇒ 迁移链没跑过"
    engine.dispose()
    return database_url


@pytest.fixture(scope="session")
def engine(migrated_database: str):
    eng = build_engine(migrated_database)
    yield eng
    eng.dispose()


@pytest.fixture()
def iam() -> MockIam:
    return MockIam(org_id=DEFAULT_ORG, user_id=DEFAULT_USER)


@pytest.fixture()
def app(engine, iam):
    settings = Settings(
        app_env="test",
        database_url=engine.url.render_as_string(hide_password=False),
        redis_url="redis://unused",
        token_secret="test-secret",
        qr_login_skip_totp=True,
    )
    return create_app(
        settings=settings,
        engine=engine,
        redis_client=fakeredis.FakeRedis(decode_responses=True),
        crm_iam=iam,
    )


@pytest.fixture()
def client(app) -> TestClient:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def session_factory(app):
    return app.state.session_factory


@pytest.fixture(autouse=True)
def _clean_tables(session_factory, request):
    """每个功能用例前清空互动 / 联系人表，保证隔离。

    性能用例（`performance` 标记）需要**保留**预先灌入的 20 万条数据 ⇒ 跳过清空。
    """
    if request.node.get_closest_marker("performance"):
        yield
        return
    with session_factory() as session:
        session.execute(text("DELETE FROM interactions"))
        session.execute(text("DELETE FROM contacts"))
        session.commit()
    yield


@pytest.fixture()
def db_session(session_factory) -> Session:
    with session_factory() as session:
        yield session
