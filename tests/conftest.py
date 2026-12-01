"""pytest 公共夹具。

⚠️ **默认跑在真 PostgreSQL 16 上**（订单 #2889 评审退回整改）：

   统一技术约定写明 SQLAlchemy 2 / Alembic / PostgreSQL 16。
   本单时间轴/留痕依赖 `crm_change_log` 的 before/after 结构与排序，
   SQLite 与 PG 差异足以「本地全绿、真栈报错」⇒ 所以**验收路径**是：

     1. 从环境变量读连接串（优先 `DATABASE_URL` / `TEST_DATABASE_URL`）；
     2. `alembic upgrade head`（执行仓库里的
        `migrations/versions/0004_create_crm_memberships.py` 等迁移）；
     3. 再补建本单的 `crm_change_log` 桩表（独立 metadata，不进主迁移链）；
     4. 再跑全部用例。

- fakeredis（state / bind_ticket / TOTP challenge 的存储）
- FakeProvider（扫码登录适配器替身）

⚠️ **SQLite 离线自检**（非验收路径）：设 `USE_SQLITE_OFFLINE=1`，或不设库 URL
   且显式允许离线时，才走 `sqlite+pysqlite:///:memory:` + `create_all`。
   这只适合断网/无 PG 时的冒烟，**不能当作本单交付证据**。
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
from app.core.db import Base, build_engine, create_all  # noqa: E402
from app.crm.change_log import ChangeLogBase, ensure_change_log_table  # noqa: E402
from app.iam.auth.passwords import hash_password  # noqa: E402
from app.iam.models import Employee, STATUS_ACTIVE, STATUS_DISABLED  # noqa: E402
from app.main import create_app  # noqa: E402
from tests.fakes.fake_qr_provider import FakeProvider  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ALLOWED_REDIRECT_URI = "https://portal.example.test/iam/qr/callback"
SQLITE_OFFLINE_URL = "sqlite+pysqlite:///:memory:"


def _env_truthy(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in {"1", "true", "yes", "on"}


def resolve_database_url() -> tuple[str, bool]:
    """返回 (url, is_sqlite_offline)。

    验收路径优先读**测试库**连接串（会 TRUNCATE）：
    `DATABASE_URL` → `TEST_DATABASE_URL`。
    不优先 `APP_DATABASE_URL`：那常是开发/生产库，测起来会把真人数据清掉。
    仅当上面两个都没设、且 `APP_DATABASE_URL` 是非 SQLite 时才回退到它。

    SQLite 仅在 `USE_SQLITE_OFFLINE=1` 时启用。
    """
    for key in ("DATABASE_URL", "TEST_DATABASE_URL"):
        raw = (os.getenv(key) or "").strip()
        if not raw:
            continue
        if raw.startswith("sqlite"):
            if not _env_truthy("USE_SQLITE_OFFLINE"):
                pytest.skip(
                    f"{key} 指向 SQLite，但未设 USE_SQLITE_OFFLINE=1。"
                    "验收请用 PostgreSQL 16；离线自检才允许 SQLite。"
                )
            return raw, True
        return raw, False

    app_url = (os.getenv("APP_DATABASE_URL") or "").strip()
    if app_url and not app_url.startswith("sqlite"):
        return app_url, False

    if _env_truthy("USE_SQLITE_OFFLINE"):
        return SQLITE_OFFLINE_URL, True

    pytest.skip(
        "未设置 DATABASE_URL / TEST_DATABASE_URL（PostgreSQL 16）。"
        "离线自检：USE_SQLITE_OFFLINE=1。"
    )


def _alembic_upgrade(url: str) -> None:
    from alembic import command
    from alembic.config import Config

    # migrations/env.py 读 APP_DATABASE_URL
    os.environ["APP_DATABASE_URL"] = url
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")


def _truncate_all(engine) -> None:
    """每个用例开始前清空业务表（PG 共享库 ⇒ 必须隔离）。

    有用例会故意 `DROP TABLE crm_change_log`（503 探针）⇒ 这里先
    `ensure_change_log_table` 把桩表补回来，再 truncate。
    """
    ensure_change_log_table(engine)
    tables = list(reversed(Base.metadata.sorted_tables)) + list(
        reversed(ChangeLogBase.metadata.sorted_tables)
    )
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
    url, _ = resolve_database_url()
    return url


@pytest.fixture(scope="session")
def using_sqlite_offline(database_url: str) -> bool:
    return database_url.startswith("sqlite")


@pytest.fixture(scope="session")
def engine(database_url: str, using_sqlite_offline: bool):
    """会话级引擎：PG 走 Alembic；SQLite 离线自检走 create_all。"""
    if using_sqlite_offline:
        eng = build_engine(database_url)
        create_all(eng)
        ensure_change_log_table(eng)
        yield eng
        eng.dispose()
        return

    # 验收路径：真 PostgreSQL + 迁移链
    _alembic_upgrade(database_url)
    eng = build_engine(database_url)
    # 桩表不进主迁移链 ⇒ 测试库显式建。
    # ⚠️ 必须先 DROP 再 create：`create_all` 不会 ALTER 已有列
    # （operation_id 64→128 这类加宽否则会继续 VARCHAR(64) 截断）。
    with eng.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS crm_change_log CASCADE"))
    ensure_change_log_table(eng)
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
    # 用例之间共享 PG 引擎 ⇒ 每次装配应用前清表，避免串数据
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
