"""企业 360 概览接口的**本地端到端压测**（订单 2935）。

流程（脚本自己起服务 ⇒ 端口/连接串不用手工对）：
    1. 连上 PostgreSQL 16（连接串来自 DATABASE_URL）⇒ 校验迁移跑过；
    2. 写入虚构种子数据（可指定规模 --seed-scale）；
    3. 起一个 uvicorn（127.0.0.1:<port>，app_env=prod ⇒ 只校验迁移、不建表）；
    4. 走**真实 IAM 口令登录**换一个访问令牌；
    5. 预热 N 次（不计时）→ 正式 R 轮、每轮 Q 次、并发 C；
    6. 输出每轮 P50/P95、P95 中位数、错误率、最大查询数、pass 判定。

用法：
    DATABASE_URL=postgresql+psycopg://app:app@127.0.0.1:55432/member_space_crm \
      python scripts/benchmark_crm_overview.py \
        --warmup 20 --rounds 5 --requests 100 --concurrency 10 --seed-scale 100 \
        --json benchmark_raw.json

口径：P95 用 **nearest-rank**（升序后取第 ⌈0.95N⌉ 个，不插值）；最终 P95 = 5 轮
P95 的**中位数**；错误率 =（非预期非 2xx + 请求异常）/ 总请求数。
"""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import statistics
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.db import build_engine, build_session_factory  # noqa: E402
from tests.crm.seed import (  # noqa: E402
    COMPANY_ID,
    SEED_PASSWORD,
    seed,
    seed_scale,
)

# 判定阈值（与任务书一致；**不随环境变化**）
P95_THRESHOLD_MS = 150.0
MAX_DB_QUERIES = 10


def percentile_nearest_rank(values: list[float], ratio: float) -> float:
    """nearest-rank 百分位（不插值）。"""
    if not values:
        return float("nan")
    ordered = sorted(values)
    index = max(1, math.ceil(ratio * len(ordered)))
    return ordered[min(index, len(ordered)) - 1]


def ensure_migrated(database_url: str) -> str:
    engine = build_engine(database_url)
    with engine.connect() as conn:
        version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
        pg_version = conn.execute(text("SELECT version()")).scalar()
    engine.dispose()
    if not version:
        raise SystemExit(
            "alembic_version 表为空 ⇒ 迁移链没跑过。先执行：alembic upgrade head"
        )
    return pg_version


def start_server(port: int, database_url: str, log_path: Path) -> subprocess.Popen:
    env = dict(os.environ)
    env["APP_DATABASE_URL"] = database_url
    env["APP_ENV"] = "prod"
    env["APP_TOKEN_SECRET"] = env.get("APP_TOKEN_SECRET", "benchmark-only-secret")
    env["REDIS_URL"] = env.get("REDIS_URL", "redis://127.0.0.1:6379/0")
    log = log_path.open("w", encoding="utf-8")
    process = subprocess.Popen(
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
        stdout=log,
        stderr=subprocess.STDOUT,
    )
    return process


def wait_ready(base_url: str, process: subprocess.Popen, timeout: float = 60.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if process.poll() is not None:
            raise SystemExit("uvicorn 启动失败（见服务日志）")
        try:
            response = httpx.get(f"{base_url}/healthz", timeout=2.0)
            if response.status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.2)
    raise SystemExit("等待服务就绪超时")


def login(base_url: str, username: str, password: str) -> str:
    response = httpx.post(
        f"{base_url}/api/iam/auth/login",
        json={"username": username, "password": password},
        timeout=10.0,
    )
    response.raise_for_status()
    return response.json()["access_token"]


def run_round(
    client: httpx.Client, url: str, headers: dict, requests: int, concurrency: int
) -> tuple[list[float], int, int, int]:
    """跑一轮：返回 (每次请求的毫秒时延, 错误数, 最大查询数, 成功数)。"""
    latencies: list[float] = []
    errors = 0
    max_queries = 0
    ok = 0

    def _one() -> None:
        nonlocal errors, max_queries, ok
        started = time.perf_counter()
        try:
            response = client.get(url, headers=headers)
            elapsed = (time.perf_counter() - started) * 1000.0
            latencies.append(elapsed)
            if response.status_code != 200:
                errors += 1
            else:
                ok += 1
                max_queries = max(max_queries, int(response.headers.get("X-DB-Queries", "0")))
        except httpx.HTTPError:
            errors += 1

    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        list(pool.map(lambda _: _one(), range(requests)))
    return latencies, errors, max_queries, ok


def main() -> int:
    parser = argparse.ArgumentParser(description="企业 360 概览接口压测")
    parser.add_argument("--warmup", type=int, default=20, help="预热次数（不计时）")
    parser.add_argument("--rounds", type=int, default=5, help="正式轮数")
    parser.add_argument("--requests", type=int, default=100, help="每轮请求数")
    parser.add_argument("--concurrency", type=int, default=10, help="并发数")
    parser.add_argument("--seed-scale", type=int, default=100, help="额外种子的企业数")
    parser.add_argument("--port", type=int, default=8000, help="本地服务端口")
    parser.add_argument("--json", dest="json_path", default="benchmark_raw.json")
    parser.add_argument("--username", default="crm.demo.admin")
    args = parser.parse_args()

    database_url = os.getenv("DATABASE_URL") or os.getenv("APP_DATABASE_URL")
    if not database_url:
        print("必须设置 DATABASE_URL")
        return 2

    pg_version = ensure_migrated(database_url)

    engine = build_engine(database_url)
    factory = build_session_factory(engine)
    with factory() as session:
        seed_info = seed(session)
        scale_info = seed_scale(session, args.seed_scale)
    print(f"种子完成：company_id={seed_info['company_id']} counts={seed_info['counts']}")
    print(f"扩展种子：额外企业 {scale_info['extra_companies']} 家")

    base_url = f"http://127.0.0.1:{args.port}"
    log_path = ROOT / "benchmark_server.log"
    process = start_server(args.port, database_url, log_path)
    try:
        wait_ready(base_url, process)
        token = login(base_url, args.username, SEED_PASSWORD)
        headers = {"Authorization": f"Bearer {token}"}
        url = f"{base_url}/api/crm/companies/{COMPANY_ID}/overview"

        with httpx.Client(timeout=10.0) as client:
            # 预热（不计时）
            run_round(client, url, headers, args.warmup, args.concurrency)

            rounds: list[dict] = []
            total_errors = 0
            total_requests = 0
            max_queries = 0
            for index in range(args.rounds):
                latencies, errors, queries, ok = run_round(
                    client, url, headers, args.requests, args.concurrency
                )
                total_errors += errors
                total_requests += len(latencies)
                max_queries = max(max_queries, queries)
                rounds.append(
                    {
                        "round": index + 1,
                        "requests": len(latencies),
                        "ok": ok,
                        "errors": errors,
                        "p50_ms": round(percentile_nearest_rank(latencies, 0.50), 3),
                        "p95_ms": round(percentile_nearest_rank(latencies, 0.95), 3),
                        "max_ms": round(max(latencies), 3),
                        "min_ms": round(min(latencies), 3),
                        "max_db_queries": queries,
                    }
                )
                print(
                    f"第 {index + 1} 轮：P50={rounds[-1]['p50_ms']}ms "
                    f"P95={rounds[-1]['p95_ms']}ms 错误={errors}"
                )

        p95_values = [r["p95_ms"] for r in rounds]
        final_p95 = statistics.median(p95_values)
        error_rate = total_errors / total_requests if total_requests else 1.0
        passed = (
            final_p95 < P95_THRESHOLD_MS
            and all(value < P95_THRESHOLD_MS for value in p95_values)
            and error_rate == 0
            and max_queries <= MAX_DB_QUERIES
        )

        with engine.connect() as conn:
            pg_settings = {
                "max_connections": conn.execute(
                    text("SHOW max_connections")
                ).scalar(),
                "shared_buffers": conn.execute(text("SHOW shared_buffers")).scalar(),
                "work_mem": conn.execute(text("SHOW work_mem")).scalar(),
                "server_version": pg_version,
            }

        result = {
            "environment": {
                "python": sys.version.split()[0],
                "platform": platform.platform(),
                "processor": platform.processor() or platform.machine(),
                "cpu_count": os.cpu_count(),
                "postgres": pg_version,
                "postgres_settings": pg_settings,
            },
            "config": {
                "warmup": args.warmup,
                "rounds": args.rounds,
                "requests_per_round": args.requests,
                "concurrency": args.concurrency,
                "seed_scale": args.seed_scale,
                "port": args.port,
            },
            "data_scale": {
                "companies": seed_info["counts"]["companies"] + scale_info["extra_companies"],
                "rows": seed_info["counts"],
                "extra_companies": scale_info["extra_companies"],
            },
            "rounds": rounds,
            "final_p95_ms": final_p95,
            "p95_threshold_ms": P95_THRESHOLD_MS,
            "error_rate": error_rate,
            "total_requests": total_requests,
            "total_errors": total_errors,
            "max_db_queries": max_queries,
            "max_db_queries_limit": MAX_DB_QUERIES,
            "pass": passed,
        }
        out_path = Path(args.json_path)
        if not out_path.is_absolute():
            out_path = ROOT / out_path
        out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

        print("\n=== 汇总 ===")
        print(f"最终 P95（中位数）= {final_p95:.3f} ms（阈值 {P95_THRESHOLD_MS} ms）")
        print(f"错误率 = {error_rate}（{total_errors}/{total_requests}）")
        print(f"单次请求最大 SQL 条数 = {max_queries}（上限 {MAX_DB_QUERIES}）")
        print(f"结论：{'PASS' if passed else 'FAIL'}")
        try:
            print(f"原始结果：{out_path.relative_to(ROOT)}")
        except ValueError:
            print(f"原始结果：{out_path}")
        return 0 if passed else 1
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:  # pragma: no cover - 兜底
            process.kill()


if __name__ == "__main__":
    raise SystemExit(main())
