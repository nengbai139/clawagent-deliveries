"""pytest 公共夹具。

⚠️ **默认跑在真 PostgreSQL 16 上**（订单 #2913 评审退回整改）：

   统一技术约定写明 SQLAlchemy 2 / Alembic / PostgreSQL 16 / Redis。
   本单关键语义（按报备方 + UTC+8 报备日限流、客户标识释放、时区感知时间戳）
   在 SQLite 与 PG 上差异足以「本地全绿、真栈报错」⇒ **验收路径**：

     1. 从环境变量读连接串（优先 `DATABASE_URL` / `TEST_DATABASE_URL`）；
     2. `alembic upgrade head`（执行
        `migrations/versions/0004_create_ref_reports.py` 等迁移）；
     3. 再跑全部用例（含 AC3 集成用例）。

- fakeredis：IAM state / bind_ticket 等非本单核心语义的替身
  （本单限流在应用层按库计数，不依赖 Redis 计数器）
- FakeProvider（扫码登录适配器替身）

"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import fakeredis
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import Settings  # noqa: E402
from app.core.db import Base, build_engine  # noqa: E402
from app.iam.auth.passwords import hash_password  # noqa: E402
from app.iam.models import Employee, STATUS_ACTIVE, STATUS_DISABLED  # noqa: E402
from app.main import create_app  # noqa: E402
from tests.fakes.fake_qr_provider import FakeProvider  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ALLOWED_REDIRECT_URI = "https://portal.example.test/iam/qr/callback"
def resolve_database_url() -> str:
    """验收路径优先读测试库（会 TRUNCATE）：`DATABASE_URL` → `TEST_DATABASE_URL`。
    不优先 `APP_DATABASE_URL`（常是开发/生产库）。
    """
    for key in ("DATABASE_URL", "TEST_DATABASE_URL"):
        raw = (os.getenv(key) or "").strip()
        if not raw:
            continue
        if raw.startswith("sqlite"):
            pytest.skip(f"{key} 指向 SQLite；验收请用 PostgreSQL 16。")
        return raw

    app_url = (os.getenv("APP_DATABASE_URL") or "").strip()
    if app_url and not app_url.startswith("sqlite"):
        return app_url

    pytest.skip("未设置 DATABASE_URL / TEST_DATABASE_URL（PostgreSQL 16）。")


def _alembic_upgrade(url: str) -> None:
    from alembic import command
    from alembic.config import Config

    os.environ["APP_DATABASE_URL"] = url
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")


def _truncate_all(engine) -> None:
    """每个用例开始前清空业务表（PG 共享库 ⇒ 必须隔离）。"""
    tables = list(reversed(Base.metadata.sorted_tables))
    if not tables:
        return
    if engine.dialect.name == "postgresql":
        names = ", ".join(f'"{t.name}"' for t in tables)
        with engine.begin() as conn:
            conn.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))
        return
    with engine.begin() as conn:
        for table in tables:
            conn.execute(table.delete())


@pytest.fixture(scope="session")
def database_url() -> str:
    return resolve_database_url()


@pytest.fixture(scope="session")
def engine(database_url: str):
    """会话级引擎：PostgreSQL + Alembic。"""
    _alembic_upgrade(database_url)
    eng = build_engine(database_url)
    yield eng
    eng.dispose()


@pytest.fixture()
def settings(database_url: str) -> Settings:
    return Settings(
        app_env="test",
        database_url=database_url,
        redis_url="redis://unused",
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
def provider() -> FakeProvider:
    return FakeProvider("fake")


@pytest.fixture()
def app(settings, engine, redis_client, provider):
    _truncate_all(engine)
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
