#!/usr/bin/env python3
"""互动列表 company_id 游标翻页压测（同机回环 HTTP）。

口径（与投标方案一致）：
- 预热 20 次；3 轮各 200 请求、并发 10；从发请求到读全响应体计时；
- 轮内 P95 用 nearest-rank（序号 ceil(0.95n)），最终取 3 轮 P95 中位数；
- 同时报 600 次总体 P95；
- 错误率 =（非 2xx + 超时 + 结构不符）/ 总请求数，门槛为最终 P95 < 100ms。

用法（先起服务，再跑本脚本）：
    DATABASE_URL='...' uvicorn app.main:create_app --factory --port 8123 &
    python scripts/benchmark_interactions.py --base-url http://127.0.0.1:8123 \
        --company-id benchmark-company
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine, text  # noqa: E402


def nearest_rank_p95(latencies: list[float]) -> float:
    s = sorted(latencies)
    k = math.ceil(0.95 * len(s))
    return s[k - 1]


def median(xs: list[float]) -> float:
    s = sorted(xs)
    n = len(s)
    if n % 2:
        return s[n // 2]
    return (s[n // 2 - 1] + s[n // 2]) / 2


def _fetch_one(client: httpx.Client, url: str, cursor: str | None, company_id: str, limit: int):
    params: dict = {"company_id": company_id, "limit": limit}
    if cursor:
        params["cursor"] = cursor
    start = time.perf_counter()
    try:
        resp = client.get(url, params=params, timeout=5.0)
        body = resp.json()
        elapsed = (time.perf_counter() - start) * 1000.0
        ok = (
            resp.status_code == 200
            and isinstance(body, dict)
            and "items" in body
            and "next_cursor" in body
        )
        return elapsed, ok
    except Exception:  # noqa: BLE001 —— 超时/结构不符都计入错误率
        return (time.perf_counter() - start) * 1000.0, False


def _collect_cursor_chain(
    client: httpx.Client, url: str, company_id: str, limit: int, count: int
) -> list[str | None]:
    """顺序走一遍翻页，收集每个页位对应的游标（第 0 位 = 首页，无游标）。"""
    chain: list[str | None] = []
    cursor = None
    for _ in range(count):
        chain.append(cursor)
        elapsed, ok = _fetch_one(client, url, cursor, company_id, limit)
        if not ok:
            break
        params: dict = {"company_id": company_id, "limit": limit}
        if cursor:
            params["cursor"] = cursor
        body = client.get(url, params=params).json()
        cursor = body.get("next_cursor")
        if cursor is None:
            break
    return chain


def run_benchmark(
    base_url: str,
    company_id: str,
    *,
    warmup: int = 20,
    rounds: int = 3,
    requests_per_round: int = 200,
    concurrency: int = 10,
    limit: int = 50,
) -> dict:
    url = base_url.rstrip("/") + "/api/crm/interactions"
    client = httpx.Client()

    # 预热 + 收集游标链（首页 + 沿 next_cursor 翻页）
    for _ in range(warmup):
        _fetch_one(client, url, None, company_id, limit)
    chain = _collect_cursor_chain(client, url, company_id, limit, requests_per_round)
    if len(chain) < requests_per_round:
        raise RuntimeError(
            f"数据不足：{company_id} 只有 {len(chain)} 页可翻，"
            f"无法完成 {requests_per_round} 请求/轮（请先跑 seed 脚本）"
        )

    round_reports = []
    all_latencies: list[float] = []
    total_ok = 0
    for r in range(rounds):
        latencies: list[float] = []
        ok_count = 0
        with ThreadPoolExecutor(max_workers=concurrency) as ex:
            futures = [
                ex.submit(_fetch_one, client, url, chain[i], company_id, limit)
                for i in range(requests_per_round)
            ]
            for fut in futures:
                elapsed, ok = fut.result()
                latencies.append(elapsed)
                if ok:
                    ok_count += 1
        errors = requests_per_round - ok_count
        round_reports.append(
            {
                "round": r + 1,
                "requests": requests_per_round,
                "ok": ok_count,
                "errors": errors,
                "p50_ms": round(median(latencies), 3),
                "p95_ms": round(nearest_rank_p95(latencies), 3),
                "min_ms": round(min(latencies), 3),
                "max_ms": round(max(latencies), 3),
            }
        )
        all_latencies.extend(latencies)
        total_ok += ok_count

    total_requests = rounds * requests_per_round
    final_p95 = median([r["p95_ms"] for r in round_reports])
    overall_p95 = nearest_rank_p95(all_latencies)
    error_rate = (total_requests - total_ok) / total_requests
    client.close()

    return {
        "rounds": round_reports,
        "final_p95_ms": round(final_p95, 3),
        "overall_p95_ms": round(overall_p95, 3),
        "error_rate": round(error_rate, 6),
        "total_requests": total_requests,
        "total_errors": total_requests - total_ok,
        "threshold_ms": 100.0,
        "pass": final_p95 < 100.0 and error_rate == 0.0,
    }


def _postgres_version(database_url: str | None) -> str | None:
    if not database_url:
        return None
    try:
        engine = create_engine(database_url)
        with engine.connect() as conn:
            return conn.execute(text("SELECT version()")).scalar()
    except Exception:  # noqa: BLE001
        return None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8123")
    parser.add_argument("--company-id", default="benchmark-company")
    parser.add_argument("--warmup", type=int, default=20)
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--requests", type=int, default=200)
    parser.add_argument("--concurrency", type=int, default=10)
    parser.add_argument("--limit", type=int, default=50)
    args = parser.parse_args()

    database_url = os.getenv("DATABASE_URL") or os.getenv("APP_DATABASE_URL")
    report = run_benchmark(
        args.base_url,
        args.company_id,
        warmup=args.warmup,
        rounds=args.rounds,
        requests_per_round=args.requests,
        concurrency=args.concurrency,
        limit=args.limit,
    )
    out = {
        "environment": {
            "python": sys.version.split()[0],
            "postgres": _postgres_version(database_url),
        },
        "config": {
            "warmup": args.warmup,
            "rounds": args.rounds,
            "requests_per_round": args.requests,
            "concurrency": args.concurrency,
            "limit": args.limit,
            "company_id": args.company_id,
            "base_url": args.base_url,
        },
        **report,
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
