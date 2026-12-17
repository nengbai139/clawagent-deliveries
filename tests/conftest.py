"""pytest 公共夹具。

- 数据库连接串从环境变量 DATABASE_URL / TEST_DATABASE_URL 读取
  （未配置时回落到 Settings 的本地默认内存库；配置 PostgreSQL 16 时直连真后端）
- fakeredis（state / bind_ticket / TOTP challenge 的存储，本地/测试替身）
- FakeProvider（扫码登录适配器替身）
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import fakeredis
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import Settings  # noqa: E402
from app.core.db import Base, _import_all_models, build_engine, create_all  # noqa: E402
from app.iam.auth.passwords import hash_password  # noqa: E402
from app.iam.models import Employee, STATUS_ACTIVE, STATUS_DISABLED  # noqa: E402
from app.main import create_app  # noqa: E402
from tests.fakes.fake_qr_provider import FakeProvider  # noqa: E402

ALLOWED_REDIRECT_URI = "https://portal.example.test/iam/qr/callback"


def _configured_database_url() -> str | None:
    """测试夹具连接串从环境变量读（DATABASE_URL / TEST_DATABASE_URL）。

    未配置时回落到 ``Settings`` 的本地默认值（进程内内存库，供不依赖数据库的
    单元测试使用）；配置了 PostgreSQL 16 时测试夹具直接连真后端，不写死 SQLite。
    """
    return os.getenv("TEST_DATABASE_URL") or os.getenv("DATABASE_URL")


@pytest.fixture()
def settings() -> Settings:
    return Settings(
        app_env="test",
        database_url=_configured_database_url() or Settings().database_url,
        redis_url=os.getenv("REDIS_URL") or Settings().redis_url,
        token_secret="test-secret",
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
def engine(settings):
    url = settings.database_url
    eng = build_engine(url)
    is_sqlite = url.startswith("sqlite")
    if is_sqlite:
        create_all(eng)
        yield eng
        eng.dispose()
        return
    # 真 PostgreSQL：每条用例前重建表，保证与原先内存库同等的用例隔离
    _import_all_models()
    Base.metadata.drop_all(eng)
    create_all(eng)
    try:
        yield eng
    finally:
        _import_all_models()
        Base.metadata.drop_all(eng)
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
