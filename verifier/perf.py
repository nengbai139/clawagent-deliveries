"""Performance sampling and threshold evaluation.

Boundary convention (matches the proposal / README):
  * P95 is the ``rank = floor(quantile * n)``-th sample (1-based) in ascending
    order, i.e. for n=50 and quantile=0.95 the 47th value (index 46). This is
    the "left-closed" boundary: the largest rank whose empirical CDF is < or =
    the nominal quantile under the left-continuous convention used here.
  * error_rate = failed responses / total requests.
  * Each round starts from a cold server process and samples `iterations`
    requests; the round P95 is compared with the threshold after taking the
    median of the round P95 values across `rounds` rounds.
"""
from __future__ import annotations

import math
import statistics
import time
from dataclasses import dataclass, field

from .config import VerifierConfig
from .http import get_json


def percentile_left_closed(values: list[float], quantile: float) -> float:
    """Left-boundary percentile: rank = floor(quantile * n), 1-based, clamped to [1, n]."""
    if not values:
        raise ValueError("percentile of empty sample")
    if not (0.0 < quantile <= 1.0):
        raise ValueError(f"quantile out of range: {quantile}")
    ordered = sorted(values)
    n = len(ordered)
    rank = math.floor(quantile * n)
    if rank < 1:
        rank = 1
    if rank > n:
        rank = n
    return ordered[rank - 1]


@dataclass
class SampleSummary:
    endpoint: str
    requests: int
    errors: int
    error_rate: float
    p50_ms: float
    p95_ms: float
    max_ms: float
    min_ms: float


@dataclass
class PerfResult:
    passed: bool
    list_p95_ms: float
    detail_p95_ms: float
    error_rate: float
    total_requests: int
    total_errors: int
    rounds: list[dict] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)


def summarize(endpoint: str, latencies: list[float], errors: int, cfg: VerifierConfig) -> SampleSummary:
    total = len(latencies)
    return SampleSummary(
        endpoint=endpoint,
        requests=total,
        errors=errors,
        error_rate=(errors / total) if total else 1.0,
        p50_ms=percentile_left_closed(latencies, 0.5),
        p95_ms=percentile_left_closed(latencies, cfg.p95_quantile),
        max_ms=max(latencies) if latencies else float("inf"),
        min_ms=min(latencies) if latencies else float("inf"),
    )


def _sample(base: str, endpoint: str, paths: list[str], cfg: VerifierConfig) -> SampleSummary:
    latencies: list[float] = []
    errors = 0
    for path in paths:
        start = time.perf_counter()
        try:
            r = get_json(base, path, cfg.http_timeout_s)
            elapsed = (time.perf_counter() - start) * 1000.0
            if r.status != 200 or r.body is None:
                errors += 1
        except Exception:  # noqa: BLE001 - timeout/connection reset counts as error
            elapsed = (time.perf_counter() - start) * 1000.0
            errors += 1
        latencies.append(elapsed)
    return summarize(endpoint, latencies, errors, cfg)


def list_paths(iterations: int) -> list[str]:
    # Distinct pages so the TTL cache cannot mask DB behaviour within one round.
    return [f"/api/orders?page={i + 1}&pageSize=20" for i in range(iterations)]


def detail_paths(iterations: int) -> list[str]:
    return [f"/api/orders/{4242 + i}" for i in range(iterations)]


def run_round(base: str, cfg: VerifierConfig) -> dict:
    list_summary = _sample(base, "list", list_paths(cfg.iterations), cfg)
    detail_summary = _sample(base, "detail", detail_paths(cfg.iterations), cfg)
    return {"list": list_summary, "detail": detail_summary}


def evaluate_rounds(rounds: list[dict], cfg: VerifierConfig) -> PerfResult:
    list_p95 = statistics.median([r["list"].p95_ms for r in rounds])
    detail_p95 = statistics.median([r["detail"].p95_ms for r in rounds])
    total_requests = sum(r["list"].requests + r["detail"].requests for r in rounds)
    total_errors = sum(r["list"].errors + r["detail"].errors for r in rounds)
    error_rate = (total_errors / total_requests) if total_requests else 1.0

    failures: list[str] = []
    if list_p95 > cfg.p95_ms:
        failures.append(f"list P95 {list_p95:.2f}ms > {cfg.p95_ms:g}ms")
    if detail_p95 > cfg.p95_ms:
        failures.append(f"detail P95 {detail_p95:.2f}ms > {cfg.p95_ms:g}ms")
    if error_rate > cfg.max_error_rate:
        failures.append(f"error_rate {error_rate:.6f} > {cfg.max_error_rate:g}")

    return PerfResult(
        passed=not failures,
        list_p95_ms=list_p95,
        detail_p95_ms=detail_p95,
        error_rate=error_rate,
        total_requests=total_requests,
        total_errors=total_errors,
        rounds=rounds,
        failures=failures,
    )
