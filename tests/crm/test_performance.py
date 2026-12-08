"""company_id 游标翻页压测（性能验收：20 万条数据下 P95 < 100ms）。

⚠️ 本文件用 `performance` 标记；功能用例请用 `-m "not performance"` 过滤。

前置：
1. `alembic upgrade head` 已建表；
2. 已跑 `scripts/seed_interactions_200k.py --count 200000 --seed 42`。

跑法：
    DATABASE_URL='postgresql+psycopg://app:app@127.0.0.1:55432/member_space_2844' \
        pytest -v tests/crm/test_performance.py -m performance
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from benchmark_interactions import run_benchmark  # noqa: E402

pytestmark = pytest.mark.performance

BENCHMARK_COMPANY = "benchmark-company"
REQUESTS_PER_ROUND = 200
LIMIT = 50


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.mark.performance
def test_company_p95(database_url, engine):
    """灌入 20 万条后按 company_id 翻页，最终 P95 < 100ms 且错误率为 0。"""
    # 校验数据量（200 请求 × limit 50 = 10000 条起）
    with engine.connect() as conn:
        n = conn.execute(
            text("SELECT count(*) FROM interactions WHERE company_id = :c"),
            {"c": BENCHMARK_COMPANY},
        ).scalar()
    if n < REQUESTS_PER_ROUND * LIMIT:
        pytest.skip(
            f"{BENCHMARK_COMPANY} 只有 {n} 条（需 ≥ {REQUESTS_PER_ROUND * LIMIT}）："
            f"先跑 `python scripts/seed_interactions_200k.py --count 200000 --seed 42`"
        )

    port = _free_port()
    env = dict(os.environ)
    env["APP_DATABASE_URL"] = database_url
    env["REDIS_URL"] = "redis://127.0.0.1:6399/0"
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:create_app",
            "--factory",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--log-level",
            "warning",
        ],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    base_url = f"http://127.0.0.1:{port}"
    try:
        # 等 /healthz 就绪
        deadline = time.time() + 30
        import httpx

        ready = False
        while time.time() < deadline:
            try:
                if httpx.get(f"{base_url}/healthz", timeout=1.0).status_code == 200:
                    ready = True
                    break
            except Exception:  # noqa: BLE001
                time.sleep(0.2)
        assert ready, "uvicorn 服务 30s 内未就绪"

        report = run_benchmark(
            base_url,
            BENCHMARK_COMPANY,
            warmup=20,
            rounds=3,
            requests_per_round=REQUESTS_PER_ROUND,
            concurrency=10,
            limit=LIMIT,
        )
    finally:
        proc.terminate()
        proc.wait(timeout=10)

    assert report["error_rate"] == 0.0, f"错误率非 0：{report}"
    assert report["final_p95_ms"] < 100.0, f"最终 P95 未达标：{report['final_p95_ms']}ms"
