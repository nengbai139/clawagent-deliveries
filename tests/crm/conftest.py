"""CRM 企业 360 概览的用例夹具。

⚠️ **数据库**：PostgreSQL 16（连接串来自 `DATABASE_URL` 环境变量），
   表由 **Alembic 迁移链**建出（根 conftest 的 `migrated_database` 夹具），
   **不是** `create_all` ⇒ ⇒ `alembic_version` 存在、迁移链真的跑过。

⚠️ **应用用 app_env="prod" 起**：这样 `create_app` 走的是
   「**不建表、只校验迁移跑过**」那条路（app/core/db.py::require_migrated）
   ⇒ ⇒ 用例跑的就是**部署形态**。
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from tests.crm.seed import SEED_PASSWORD, seed

ROLE_USERNAMES = {
    "admin": "crm.demo.admin",
    "sales": "crm.demo.sales",
    "viewer": "crm.demo.viewer",
}


@pytest.fixture()
def crm_settings(database_url: str) -> Settings:
    return Settings(
        app_env="prod",
        database_url=database_url,
        redis_url="redis://unused",
        token_secret="test-secret-2935",
        token_ttl_seconds=3600,
        qr_state_ttl_seconds=300,
        qr_bind_ticket_ttl_seconds=300,
        qr_login_skip_totp=True,
        qr_redirect_allowlist=("https://portal.example.test/iam/qr/callback",),
    )


@pytest.fixture()
def crm_app(crm_settings, engine, redis_client, provider):
    return create_app(
        settings=crm_settings,
        engine=engine,
        redis_client=redis_client,
        providers=[provider],
    )


@pytest.fixture()
def crm_client(crm_app) -> TestClient:
    with TestClient(crm_app) as client:
        yield client


@pytest.fixture()
def seeded(session_factory) -> dict:
    """写入 8 类对象的虚构种子数据，返回统计信息。"""
    with session_factory() as session:
        return seed(session)


def login(client: TestClient, role: str = "admin") -> str:
    """走**真实的 IAM 口令登录**换一个访问令牌（返回 Authorization 头的值）。"""
    response = client.post(
        "/api/iam/auth/login",
        json={"username": ROLE_USERNAMES[role], "password": SEED_PASSWORD},
    )
    assert response.status_code == 200, response.text
    return f"Bearer {response.json()['access_token']}"


def auth_header(client: TestClient, role: str = "admin") -> dict:
    return {"Authorization": login(client, role)}
