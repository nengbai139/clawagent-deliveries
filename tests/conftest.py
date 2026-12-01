"""pytest 公共夹具。

⚠️ **默认跑在真 PostgreSQL 16 上**（统一技术约定对齐）：

   统一技术约定写明 SQLAlchemy 2 / Alembic / PostgreSQL 16 / Redis。
   测试夹具若钉死 SQLite `create_all`，迁移链不会被执行。**验收路径**：

     1. 从环境变量读连接串（优先 `DATABASE_URL` / `TEST_DATABASE_URL`）；
     2. `alembic upgrade head`（执行仓库里已有的迁移链）；
     3. 再跑全部用例。

- fakeredis：IAM state / bind_ticket 的替身（扫码登录用例用）
- FakeProvider（扫码登录适配器替身）
"""

from __future__ import annotations

import sys

# ⚠️ **Python 版本门**（实测 2026-12-01，订单 #2913/#2961/#2963/#2974/#2889）。
#
# `pyproject.toml` 里写了 `requires-python = ">=3.11"` ⇒ ⇒ 但
# `pip install -r requirements.txt` **不看它** ⇒ ⇒ 陌生人用系统 Python 3.9
# 装完依赖后 ⇒ ⇒ 撞上的是 SQLAlchemy 的一坨天书：
#   `MappedAnnotationError: Could not resolve all types within mapped
#    annotation: "Mapped[str | None]"`
# ⇒ ⇒ 那看着像「代码坏了」⇒ ⇒ 其实只是**版本不对**（`str | None` 是 3.10+
# 语法）⇒ ⇒ 所以这里**先拦一道**，把话说明白。
#
# ⚠️ **为什么放 conftest 顶部**（而不是 README 里写一句）：README 会被跳过
# ⇒ ⇒ 而 conftest 是 pytest **第一个**加载的文件 ⇒ ⇒ 版本不对时**第一眼**
# 就看到这句话 ⇒ ⇒ 不会先去读一堆 SQLAlchemy 栈。
if sys.version_info < (3, 11):
    raise RuntimeError(
        f"本单要求 Python 3.11+（当前 {sys.version.split()[0]}）\n"
        f"代码用了 3.10+ 的类型语法（`str | None`）⇒ ⇒ 3.9 上装完依赖后会撞\n"
        f"SQLAlchemy 的 `MappedAnnotationError` 天书 ⇒ ⇒ 那是**版本不对**，不是代码坏了。\n"
        f"请用 3.11+ 重跑，例如：`python3.11 -m venv .v && .v/bin/pip install -r requirements.txt`"
    )

import os
from pathlib import Path

import fakeredis
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import Settings  # noqa: E402
from app.core.db import Base, build_engine, create_all  # noqa: E402
from app.iam.auth.passwords import hash_password  # noqa: E402
from app.iam.models import Employee, STATUS_ACTIVE, STATUS_DISABLED  # noqa: E402
from app.main import create_app  # noqa: E402
from tests.fakes.fake_qr_provider import FakeProvider  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ALLOWED_REDIRECT_URI = "https://portal.example.test/iam/qr/callback"


def resolve_database_url() -> str:
    """验收路径优先读测试库（会 TRUNCATE）：`DATABASE_URL` → `TEST_DATABASE_URL`。
    不优先 `APP_DATABASE_URL`（常是开发/生产库）。

    ⚠️ **为什么这里是「报错」而不是「跳过」**（实测 2026-12-01，订单 #2889
    评审退回整改的同款问题）：

    若「没配数据库」只是 `pytest.skip` ⇒ ⇒ pytest 的**退出码仍是 0** ⇒ ⇒
    评审/CI 看到「全绿」⇒ ⇒ 而真相是**那批用例一条没跑** ⇒ ⇒ ⇒ 这是
    **假绿** ⇒ ⇒ ⇒ 所以这里**必须报错**（退出码非 0）。

    ⚠️ **SQLite 同理**：默认也**报错** ⇒ ⇒ SQLite 冒烟出来的绿灯**不能当
    交付证据**。但评审说过「SQLite 路径**可**保留为离线自检并标注清楚」
    ⇒ ⇒ 所以留了显式开关 `ALLOW_SQLITE_SELFCHECK=1` ⇒ ⇒ 开了才允许跑
    ⇒ ⇒ 而且跑的时候**报告头部会标红**「不是交付证据」。
    """
    for key in ("DATABASE_URL", "TEST_DATABASE_URL"):
        raw = (os.getenv(key) or "").strip()
        if not raw:
            continue
        if raw.startswith("sqlite"):
            if os.getenv("ALLOW_SQLITE_SELFCHECK") == "1":
                return raw
            pytest.fail(
                f"{key} 指向 SQLite ⇒ 本单的验收路径是 PostgreSQL 16\n"
                f"（SQLite 冒烟绿灯不能当交付证据）\n"
                f"请设 DATABASE_URL=postgresql+psycopg://… 再跑。\n"
                f"（确实只想做离线自检 ⇒ 显式设 ALLOW_SQLITE_SELFCHECK=1，"
                f"但那份结果不能当交付证据）",
                pytrace=False,
            )
        return raw

    app_url = (os.getenv("APP_DATABASE_URL") or "").strip()
    if app_url and not app_url.startswith("sqlite"):
        return app_url
    if app_url.startswith("sqlite") and os.getenv("ALLOW_SQLITE_SELFCHECK") == "1":
        return app_url

    pytest.fail(
        "未设置 DATABASE_URL / TEST_DATABASE_URL ⇒ 验收路径是 PostgreSQL 16\n"
        "请先起库并导出连接串，例如：\n"
        "  docker run -d --name claw2889-pg -p 55432:5432 "
        "-e POSTGRES_USER=claw -e POSTGRES_PASSWORD=claw "
        "-e POSTGRES_DB=claw2963 postgres:16-alpine\n"
        "  export DATABASE_URL='postgresql+psycopg://claw:claw@127.0.0.1:55432/claw2963'\n"
        "  export APP_DATABASE_URL=\"$DATABASE_URL\"\n"
        "（不配就报错而不是跳过 ⇒ 免得「一条没跑」被当成「全绿」）",
        pytrace=False,
    )
    raise AssertionError("unreachable")  # pragma: no cover


def pytest_report_header(config) -> str:
    """在报告头部打出**这次到底跑在哪个后端上**。

    ⚠️ **为什么要有这一行**：任何人拿到控制台输出 / JUnit XML，都不用再猜
    「这份证据跑在哪个后端上」⇒ ⇒ 对准评审退回的理由（证据全来自内存 SQLite）。
    """
    url = (
        os.getenv("DATABASE_URL")
        or os.getenv("TEST_DATABASE_URL")
        or os.getenv("APP_DATABASE_URL")
        or ""
    ).strip()
    if url.startswith("sqlite"):
        return (
            "数据库后端：**SQLite（⚠️ 离线自检，不是交付证据 —— "
            "本单验收路径是 PostgreSQL 16）**"
        )
    if not url:
        return "数据库后端：**未配置**（⇒ 用例会报错，不会静默跳过）"
    return f"数据库后端：**PostgreSQL**（{url.split('@')[-1]}）"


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
    if database_url.startswith("sqlite"):
        # ⚠️ **离线自检路径**（`ALLOW_SQLITE_SELFCHECK=1`）⇒ ⇒
        #    ① **不能用 `:memory:`** ⇒ ⇒ SQLite 的内存库是**每个连接一个独立
        #    的库** ⇒ ⇒ alembic 那条连接建的表，测试这条连接**看不见**
        #    （实测：全在 setup 里报 "no such table"）⇒ ⇒ 改用**临时文件库**
        #    ⇒ ⇒ 同进程内所有连接看的是同一个文件；
        #    ② 不跑 alembic ⇒ ⇒ 改用 `create_all` 建表（迁移链是给真栈验的）。
        eng = build_engine(_sqlite_file_url())
        create_all(eng)
    else:
        _alembic_upgrade(database_url)
        eng = build_engine(database_url)
    yield eng
    eng.dispose()


def _sqlite_file_url() -> str:
    """离线自检用的**临时文件** SQLite（不是 `:memory:`）。"""
    import tempfile

    path = os.path.join(tempfile.mkdtemp(prefix="crm2963-selfcheck-"), "selfcheck.db")
    return f"sqlite+pysqlite:///{path}"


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
        # ⚠️ **离线自检路径**才允许自动建表（SQLite 临时文件库没有
        #    `alembic_version`）⇒ ⇒ 真栈路径**不走**这里 ⇒ ⇒ 建表权仍
        #    只归迁移链。
        allow_auto_create_tables=database_url.startswith("sqlite"),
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
