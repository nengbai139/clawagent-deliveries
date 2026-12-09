"""数据安全与合规模块的测试夹具（SQLite 内存库 + 内存 KMS + TestClient）。"""

from __future__ import annotations

import sys
from pathlib import Path

import fakeredis
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.core.config import Settings  # noqa: E402
from app.core.db import build_engine, create_all  # noqa: E402
from app.main import create_app  # noqa: E402
from app.security.vault import HashiCorpVaultKms  # noqa: E402

# 固定种子密钥（32 字节）便于单测复现轮换行为（从版本 1 起）
SEED_KEYS = {
    1: b"k" * 32,
}


@pytest.fixture()
def security_engine():
    eng = build_engine("sqlite+pysqlite:///:memory:")
    create_all(eng)
    return eng


@pytest.fixture()
def kms():
    return HashiCorpVaultKms(seed_keys=dict(SEED_KEYS))


@pytest.fixture()
def security_app(security_engine, kms):
    app = create_app(
        settings=Settings(app_env="test", database_url="sqlite+pysqlite:///:memory:", token_secret="test"),
        engine=security_engine,
        redis_client=fakeredis.FakeRedis(decode_responses=True),
        kms=kms,
    )
    return app


@pytest.fixture()
def client(security_app):
    with TestClient(security_app) as c:
        yield c


@pytest.fixture()
def session_factory(security_app):
    return security_app.state.session_factory


@pytest.fixture()
def db_session(session_factory):
    with session_factory() as session:
        yield session
