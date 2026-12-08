"""pytest 公共夹具。

- 数据库：**PostgreSQL 16** ⇒ 连接串**只从环境变量读**
  （`DATABASE_URL`，兼容 `APP_DATABASE_URL`）⇒ ⇒ **不把库钉死成 SQLite**；
- 表由 **Alembic 迁移链**建出（session 级跑一次 `alembic upgrade head`）
  ⇒ ⇒ 不用 `create_all` 顶替（`alembic_version` 表存在才算迁移跑过）；
- Redis：fakeredis（state / bind_ticket / TOTP challenge 的存储）；
- 扫码登录适配器：FakeProvider。

⚠️ **为什么把模块级的 `app.main:app` 隔离掉**：`app/main.py` 在 import 时就会
   `create_app()`（按 `APP_DATABASE_URL` 建引擎 + 建表）⇒ ⇒ 如果测试进程里带着
   `APP_DATABASE_URL`，它会在**迁移之前**往真库里 `create_all` ⇒ ⇒ 迁移链再跑
   就会撞「relation already exists」⇒ ⇒ 测试进程里把 `APP_DATABASE_URL` /
   `APP_ENV` 摘掉，测试用的库**只**由 `DATABASE_URL` 决定。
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

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# ⚠️ 必须在 import app.main **之前**摘掉（见模块 docstring 的说明）
_TEST_DATABASE_URL = os.getenv("DATABASE_URL") or os.getenv("APP_DATABASE_URL")
os.environ.pop("APP_DATABASE_URL", None)
os.environ.pop("APP_ENV", None)

from app.core.config import Settings  # noqa: E402
from app.core.db import Base, build_engine, build_session_factory  # noqa: E402
from app.iam.auth.passwords import hash_password  # noqa: E402
from app.iam.models import Employee, STATUS_ACTIVE, STATUS_DISABLED  # noqa: E402
from app.main import create_app  # noqa: E402
from tests.fakes.fake_qr_provider import FakeProvider  # noqa: E402

ALLOWED_REDIRECT_URI = "https://portal.example.test/iam/qr/callback"
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def database_url() -> str:
    """测试用的数据库连接串（**只从环境变量读**）。"""
    url = _TEST_DATABASE_URL
    if not url:
        pytest.fail(
            "必须设置 DATABASE_URL（例："
            "postgresql+psycopg://app:app@127.0.0.1:55432/member_space_crm）"
            "——测试不再用 SQLite（钉死 SQLite ⇒ 用例跑不到真后端上）"
        )
    return url


@pytest.fixture(scope="session")
def migrated_database(database_url: str) -> str:
    """跑 `alembic upgrade head`（**表由迁移链建出**）并校验版本表。"""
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


def _truncate_all(engine) -> None:
    """清空所有业务表（保留 alembic_version）⇒ 每个用例都从干净状态开始。"""
    from app.core.db import _import_all_models

    _import_all_models()
    names = sorted(Base.metadata.tables)
    if not names:
        return
    quoted = ", ".join(f'"{name}"' for name in names)
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE TABLE {quoted} RESTART IDENTITY CASCADE"))


@pytest.fixture()
def settings(database_url: str) -> Settings:
    return Settings(
        app_env="test",
        database_url=database_url,
        redis_url="redis://unused",
        token_secret="test-secret-2935",
        token_ttl_seconds=3600,
        qr_state_ttl_seconds=300,
        qr_bind_ticket_ttl_seconds=300,
        qr_login_skip_totp=True,
        qr_redirect_allowlist=(ALLOWED_REDIRECT_URI,),
    )


@pytest.fixture()
def redis_client():
    return fakeredis.FakeRedis(decode_responses=True)


@pytest.fixture()
def engine(migrated_database: str):
    eng = build_engine(migrated_database)
    _truncate_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture()
def provider() -> FakeProvider:
    return FakeProvider("fake")


@pytest.fixture()
def app(settings, engine, redis_client, provider):
    return create_app(
        settings=settings,
        engine=engine,
        redis_client=redis_client,
        providers=[provider],
    )


@pytest.fixture()
def client(app) -> TestClient:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def session_factory(app):
    return app.state.session_factory


@pytest.fixture()
def make_employee(session_factory):
    """造一个虚构员工（口令 hash 走标准库 pbkdf2）。"""

    def _make(
        username: str = "zhang.san",
        password: str = "correct-horse-battery",
        *,
        status: str = STATUS_ACTIVE,
        totp_enabled: bool = False,
        totp_secret: str | None = None,
        org_id: str = "org-001",
        site_id: str | None = "site-001",
        display_name: str = "张三（虚构）",
        role: str = "viewer",
    ) -> Employee:
        with session_factory() as session:
            employee = Employee(
                org_id=org_id,
                site_id=site_id,
                username=username,
                display_name=display_name,
                password_hash=hash_password(password, iterations=1000),
                status=status,
                totp_enabled=totp_enabled,
                totp_secret=totp_secret,
                role=role,
                created_by="test",
            )
            session.add(employee)
            session.commit()
            session.refresh(employee)
            session.expunge(employee)
            return employee

    return _make


@pytest.fixture()
def employee(make_employee) -> Employee:
    return make_employee()


@pytest.fixture()
def disabled_employee(make_employee) -> Employee:
    return make_employee(
        username="disabled.user", status=STATUS_DISABLED, display_name="停用员工（虚构）"
    )


@pytest.fixture()
def db_session(session_factory) -> Session:
    with session_factory() as session:
        yield session
