#!/usr/bin/env python3
"""性能探针：对公开 API 批量发请求，3 轮取 P95 中位数，并统计错误率。

错误率定义：非 2xx 响应数 / 期望响应数。阈值写在脚本常量里，不依赖被测实现。
"""
import argparse
import json
import math
import statistics
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import requests

P95_THRESHOLD_MS = 500.0
MAX_ERROR_RATE = 0.0
ROUNDS = 3
CONCURRENCY = 8
REQUESTS_PER_ROUND = 240
TIMEOUT_SECONDS = 10.0


def _p95_ms(latencies_ms):
    if not latencies_ms:
        return float("inf")
    ordered = sorted(latencies_ms)
    idx = max(0, math.ceil(0.95 * len(ordered)) - 1)
    return ordered[idx]


def _one_round(base_url, concurrency, requests_per_round, path):
    latencies = []
    errors = []
    lock = threading.Lock()
    per_worker = max(1, requests_per_round // concurrency)

    def worker():
        local_latencies = []
        local_errors = []
        session = requests.Session()
        for _ in range(per_worker):
            started = time.perf_counter()
            try:
                resp = session.get(base_url + path, timeout=TIMEOUT_SECONDS)
                elapsed_ms = (time.perf_counter() - started) * 1000.0
                local_latencies.append(elapsed_ms)
                if not (200 <= resp.status_code < 300):
                    local_errors.append(f"status={resp.status_code}")
                else:
                    payload = resp.json()
                    if not isinstance(payload, list):
                        local_errors.append("non-list-json")
                    elif path == "/api/orders" and payload:
                        first = payload[0]
                        if not (isinstance(first, dict) and "items" in first and "totalCents" in first):
                            local_errors.append("legacy-order-shape")
            except Exception as exc:  # noqa: BLE001
                elapsed_ms = (time.perf_counter() - started) * 1000.0
                local_latencies.append(elapsed_ms)
                local_errors.append(type(exc).__name__)
        with lock:
            latencies.extend(local_latencies)
            errors.extend(local_errors)

    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = [pool.submit(worker) for _ in range(concurrency)]
        for f in futures:
            f.result()

    total = requests_per_round if requests_per_round % concurrency == 0 else per_worker * concurrency
    total = max(total, len(latencies))
    return {
        "requests": len(latencies),
        "errors": len(errors),
        "error_rate": (len(errors) / len(latencies)) if latencies else 1.0,
        "p95_ms": round(_p95_ms(latencies), 3),
        "mean_ms": round(statistics.fmean(latencies), 3) if latencies else None,
    }


def run_perf(base_url, rounds=ROUNDS, concurrency=CONCURRENCY,
             requests_per_round=REQUESTS_PER_ROUND, path="/api/orders"):
    base_url = base_url.rstrip("/")
    round_results = [
        _one_round(base_url, concurrency, requests_per_round, path)
        for _ in range(rounds)
    ]
    p95s = [r["p95_ms"] for r in round_results]
    error_rates = [r["error_rate"] for r in round_results]
    total_requests = sum(r["requests"] for r in round_results)
    total_errors = sum(r["errors"] for r in round_results)
    return {
        "path": path,
        "rounds": rounds,
        "concurrency": concurrency,
        "requests_per_round": requests_per_round,
        "round_results": round_results,
        "median_p95_ms": round(statistics.median(p95s), 3),
        "max_error_rate": max(error_rates),
        "total_requests": total_requests,
        "total_errors": total_errors,
        "p95_threshold_ms": P95_THRESHOLD_MS,
        "max_error_rate_threshold": MAX_ERROR_RATE,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8080")
    parser.add_argument("--path", default="/api/orders")
    parser.add_argument("--rounds", type=int, default=ROUNDS)
    parser.add_argument("--concurrency", type=int, default=CONCURRENCY)
    parser.add_argument("--requests-per-round", type=int, default=REQUESTS_PER_ROUND)
    args = parser.parse_args()
    result = run_perf(args.base_url, args.rounds, args.concurrency, args.requests_per_round, args.path)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    ok = result["median_p95_ms"] <= P95_THRESHOLD_MS and result["max_error_rate"] <= MAX_ERROR_RATE
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
