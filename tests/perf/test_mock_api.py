"""压测实验台 API 的测试（订单 #2982）。

⚠️ **后端只有 PostgreSQL 16**（订单 #2982 修订）：连接串**只从环境变量读**
⇒ 没有 PostgreSQL 就**整组 skip**（不退化成别的数据库）。
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.config import DbPoolSettings
from bench_app.mock_api import create_app
from bench_app.settings import LabSettings
from tests.support import postgres


def _settings() -> LabSettings:
    return LabSettings(
        database_url=postgres.require_pg_url(),
        pool=DbPoolSettings(
            pool_size=3,
            max_overflow=2,
            pool_timeout_seconds=7,
            pool_recycle_seconds=60,
        ),
        api_workers=1,
        read_ratio=0.8,
        host="127.0.0.1",
        port=1,
        seed=1,
        tenants=1,
        records_per_tenant=1,
        db_work_ms=0,
    )


def test_健康检查() -> None:
    with TestClient(create_app(_settings())) as client:
        response = client.get("/healthz")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}


def test_生效配置接口回显连接池参数() -> None:
    with TestClient(create_app(_settings())) as client:
        payload = client.get("/api/lab/config").json()
    assert payload["pool_size"] == 3
    assert payload["max_overflow"] == 2
    assert payload["pool_timeout_seconds"] == 7
    assert payload["pool_recycle_seconds"] == 60
    assert payload["max_connections_per_worker"] == 5
    assert payload["api_workers"] == 1
    # 凭据不进接口
    assert "password" not in payload["database_url"]
