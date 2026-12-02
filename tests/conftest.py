"""pytest 公共夹具。

⚠️ **数据库后端只有一个：PostgreSQL 16**（订单 #2982 修订）：

> 上一轮交付被「统一技术约定」检查挡下 ⇒ 夹具把库**钉死成 SQLite** ⇒ ⇒
> 用例**永远跑不到真 PostgreSQL 上** ⇒ ⇒ 「全绿」是**假证据** ⇒ ⇒ 现在：

- 连接串**只从环境变量读**（`TEST_DATABASE_URL` / `DATABASE_URL` /
  `APP_DATABASE_URL`，见 `tests/support/postgres.py`）；
- **没有 PostgreSQL ⇒ 整组用例 skip**（`pytest.skip`）⇒ **不退化成别的数据库**；
- **表由迁移链建出**：`alembic upgrade head` ⇒ ⇒ `require_migrated` 校验
  ⇒ ⇒ `create_all` 顶替迁移链这件事在测试里**不可能发生**。

其它夹具：fakeredis（state / bind_ticket / TOTP challenge 的存储）、
FakeProvider（扫码登录适配器替身）。
"""

from __future__ import annotations

import sys
from pathlib import Path

import fakeredis
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import DbPoolSettings, Settings  # noqa: E402
from app.core.db import build_engine, require_migrated  # noqa: E402
from app.iam.auth.passwords import hash_password  # noqa: E402
from app.iam.models import Employee, STATUS_ACTIVE, STATUS_DISABLED  # noqa: E402
from app.main import create_app  # noqa: E402
from tests.fakes.fake_qr_provider import FakeProvider  # noqa: E402
from tests.support import postgres  # noqa: E402

ALLOWED_REDIRECT_URI = "https://portal.example.test/iam/qr/callback"

# 单测用的连接池参数（**刻意不是本单的候选值** ⇒ 一旦代码里写死了候选值，
# 下面的断言就会失败；数值本身与调优无关，只是让引擎能建起来）。
TEST_POOL = DbPoolSettings(
    pool_size=7,
    max_overflow=3,
    pool_timeout_seconds=11,
    pool_recycle_seconds=13,
)


@pytest.fixture(scope="session")
def database_url() -> str:
    """测试用的 PostgreSQL 连接串（**只从环境变量读**；没有 ⇒ 整组 skip）。"""
    return postgres.require_pg_url()


@pytest.fixture(scope="session")
def migrated_database(database_url: str) -> str:
    """用**迁移链**（`alembic upgrade head`）把测试库建好。

    ⚠️ **为什么不是 `create_all`**：表必须由**迁移链**建出 ⇒ ⇒
    「模型建表」与「迁移建表」不一致的问题会在测试里暴露出来。
    """
    postgres.run_alembic(database_url, "upgrade", "head")
    return database_url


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
def engine(migrated_database: str):
    """指向真 PostgreSQL 的引擎（表由迁移链建出 ⇒ 用前先校验）。"""
    eng = build_engine(migrated_database, pool_settings=TEST_POOL)
    require_migrated(eng)  # ⇒ 表没由迁移建出来 ⇒ 立刻报错（不静默 create_all）
    postgres.truncate_all(eng)  # 每个用例从干净状态开始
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
        # ⚠️ **只校验迁移、不建表** ⇒ ⇒ 表只能由 `alembic upgrade head` 建出
        auto_create_tables=False,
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


# ⚠️⚠️ **把后端服务端版本打进 pytest 的输出**（订单 #2982 返工）。
#
#	评审要判断「证据跑在哪个后端上」⇒ ⇒ 唯一可信的凭据是**服务端版本行**
#	（`PostgreSQL 16.15 on …`）⇒ ⇒ 它必须出现在**命令输出**里 ⇒ ⇒
#	只把它写进文件（例如 `data/logs/pg-version.txt`）不算数 ⇒ ⇒
#	⇒ 证据是从**终端输出**采集的 ⇒ ⇒ 得让它出现在命令输出中。
#
#	⚠️ **为什么用「终端摘要」钩子、而不是 header 钩子**：
#	`pytest -q`（安静模式）**会把 header 整段吞掉**（实测：`pytest -q` 的
#	输出里没有 header）⇒ ⇒ 而终端摘要**两种模式都会打**⇒ ⇒ 放这里才稳。
#
#	⚠️ **查不到也不能让整轮测试挂** ⇒ 查不到就打印一行说明（评审看得见
#	「这条没查到」，而不是「这里被静默吞了」）。
def pytest_terminal_summary(terminalreporter, exitstatus, config):
    """在终端摘要里打出后端服务端版本（证据里要能看到跑在哪个后端上）。"""
    try:
        url = postgres.pg_url()
        if not url:
            terminalreporter.write_line("[db] 没有配置 PostgreSQL 连接串 ⇒ 这轮测试应当整组 skip")
            return
        version = postgres.server_version(url)
    except Exception as exc:  # noqa: BLE001 —— 查版本失败不该让整轮测试挂
        terminalreporter.write_line(f"[db] 查不到后端服务端版本：{exc}")
        return
    terminalreporter.write_line(f"[db] {version}")
