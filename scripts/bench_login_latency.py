"""抗账号枚举耗时对比（订单 #2949）。

测「账号不存在」与「密码错误」两条 401 路径的验密耗时：
- 真实账号用与生产一致的 DEFAULT_ITERATIONS 哈希；
- 未知账号走 verify_dummy_password（同样 DEFAULT_ITERATIONS）；
- 每场景预热 5 次不计入，正式 30 次，升序后 P50=(x15+x16)/2、P95=x29。

用法：python3 scripts/bench_login_latency.py
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import fakeredis

from app.core.config import Settings
from app.core.db import build_engine, create_all
from app.iam.auth.passwords import DEFAULT_ITERATIONS, hash_password
from app.iam.models import Employee
from app.main import create_app
from tests.conftest import ALLOWED_REDIRECT_URI


def bench(client, payload, warmup: int = 5, samples: int = 30) -> list[float]:
    for _ in range(warmup):
        client.post("/api/iam/auth/login", json=payload)
    times = []
    for _ in range(samples):
        start = time.perf_counter()
        client.post("/api/iam/auth/login", json=payload)
        times.append((time.perf_counter() - start) * 1000)
    return sorted(times)


def report(name: str, times: list[float]) -> dict:
    p50 = (times[14] + times[15]) / 2
    p95 = times[28]
    print(f"{name}: n={len(times)} p50={p50:.2f}ms p95={p95:.2f}ms")
    return {"name": name, "p50": p50, "p95": p95}


def main() -> None:
    settings = Settings(
        app_env="test",
        database_url="sqlite+pysqlite:///:memory:",
        redis_url="redis://unused",
        token_secret="test-secret",
        qr_redirect_allowlist=(ALLOWED_REDIRECT_URI,),
        # 测的是验密耗时，不是锁定阈值：把阈值抬到足够大，避免样本中途被 423 污染
        login_account_fail_threshold=100000,
        login_ip_fail_threshold=100000,
    )
    engine = build_engine("sqlite+pysqlite:///:memory:")
    create_all(engine)
    redis_client = fakeredis.FakeRedis(decode_responses=True)
    app = create_app(settings=settings, engine=engine, redis_client=redis_client)

    with app.state.session_factory() as session:
        session.add(
            Employee(
                org_id="org-001",
                username="bench.user",
                display_name="虚构员工",
                password_hash=hash_password("correct-horse-battery", iterations=DEFAULT_ITERATIONS),
                created_by="bench",
            )
        )
        session.commit()

    from fastapi.testclient import TestClient

    with TestClient(app) as client:
        unknown = bench(
            client,
            {"org_code": "org-001", "login_name": "no.such.user", "password": "whatever"},
        )
        wrong = bench(
            client,
            {"org_code": "org-001", "login_name": "bench.user", "password": "wrong-password"},
        )

    r_unknown = report("unknown_account", unknown)
    r_wrong = report("wrong_password", wrong)
    print(f"p50 diff = {abs(r_unknown['p50'] - r_wrong['p50']):.2f}ms")
    print(f"p95 diff = {abs(r_unknown['p95'] - r_wrong['p95']):.2f}ms")


if __name__ == "__main__":
    main()
