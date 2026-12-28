"""Capacity check: locust load generator + pure statistical evaluation.

Rules (TASK.md §4):
  * 5 rounds; drop the highest and lowest value, take the median of the
    remaining 3 rounds, computed independently for P95, throughput and error.
  * P95 latency <= p95_ms_limit.
  * throughput >= rps_min (requests/second).
  * error rate = non-2xx responses / total responses * 100 <= error_rate_max_pct.
  * Thresholds are inclusive (<= / >=).

The pure functions (error_rate_pct, trimmed_median, evaluate_rounds,
parse_locust_stats_csv) have no I/O and are the target of mutation testing.
Threshold numbers live in grader/config.py, not here.
"""
from __future__ import annotations

import csv
import io
import os
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import redis
from sqlalchemy import create_engine, text


@dataclass(frozen=True)
class Thresholds:
    p95_ms_limit: float
    rps_min: float
    error_rate_max_pct: float
    rounds: int = 5


@dataclass(frozen=True)
class RoundSample:
    requests: int
    failures: int
    p95_ms: float
    rps: float


def error_rate_pct(requests: int, failures: int) -> float:
    """Percentage of non-2xx responses; an empty round is a 100% failure."""
    if requests <= 0:
        return 100.0
    return (failures / requests) * 100.0


def trimmed_median(values: List[float]) -> float:
    """Drop one lowest and one highest sample, then take the median.

    For the standard 5 rounds this is the middle value of the middle 3.
    For even-sized trimmed input the two central values are averaged.
    """
    if not values:
        raise ValueError("trimmed_median requires at least one value")
    ordered = sorted(values)
    if len(ordered) >= 3:
        trimmed = ordered[1:-1]
    else:
        trimmed = ordered
    count = len(trimmed)
    middle = count // 2
    if count % 2 == 1:
        return trimmed[middle]
    return (trimmed[middle - 1] + trimmed[middle]) / 2.0


def evaluate_rounds(samples: List[RoundSample], thresholds: Thresholds) -> Dict[str, Any]:
    """Aggregate per-round samples according to the published rules."""
    if len(samples) != thresholds.rounds:
        raise ValueError(f"expected {thresholds.rounds} rounds, got {len(samples)}")

    p95_values = [sample.p95_ms for sample in samples]
    rps_values = [sample.rps for sample in samples]
    error_values = [error_rate_pct(sample.requests, sample.failures) for sample in samples]

    p95_ms = trimmed_median(p95_values)
    throughput_rps = trimmed_median(rps_values)
    error_rate = trimmed_median(error_values)

    checks = {
        "p95_ms": {
            "value": p95_ms,
            "limit": thresholds.p95_ms_limit,
            "comparison": "<=",
            "passed": p95_ms <= thresholds.p95_ms_limit,
        },
        "throughput_rps": {
            "value": throughput_rps,
            "minimum": thresholds.rps_min,
            "comparison": ">=",
            "passed": throughput_rps >= thresholds.rps_min,
        },
        "error_rate_pct": {
            "value": error_rate,
            "limit": thresholds.error_rate_max_pct,
            "comparison": "<=",
            "passed": error_rate <= thresholds.error_rate_max_pct,
        },
    }
    passed = all(entry["passed"] for entry in checks.values())
    return {
        "passed": passed,
        "aggregate": checks,
        "rounds": [
            {
                "requests": sample.requests,
                "failures": sample.failures,
                "p95_ms": sample.p95_ms,
                "rps": sample.rps,
                "error_rate_pct": error_rate_pct(sample.requests, sample.failures),
            }
            for sample in samples
        ],
    }


def parse_locust_stats_csv(content: str) -> RoundSample:
    """Read the Aggregated row from a locust --csv stats file."""
    reader = csv.DictReader(io.StringIO(content))
    for row in reader:
        if row.get("Name") == "Aggregated":
            return RoundSample(
                requests=int(float(row["Request Count"])),
                failures=int(float(row["Failure Count"])),
                p95_ms=float(row["95%"]),
                rps=float(row["Requests/s"]),
            )
    raise ValueError("locust stats CSV has no Aggregated row")


def _locustfile_path() -> Path:
    return Path(__file__).resolve().parents[1] / "locustfile.py"


def _load_catalog(database_url: str) -> Dict[str, Any]:
    engine = create_engine(database_url, future=True)
    try:
        with engine.connect() as conn:
            products = conn.execute(
                text("SELECT product_id, price_cents FROM products ORDER BY product_id")
            ).all()
            users = conn.execute(text("SELECT user_id FROM users ORDER BY user_id")).all()
    finally:
        engine.dispose()
    return {
        "products": [{"product_id": int(r[0]), "price_cents": int(r[1])} for r in products],
        "users": [int(r[0]) for r in users],
    }


def reset_round_state(database_url: str, redis_url: str, attempts: int = 5) -> None:
    """Truncate orders and restore stock + Redis cache before each round.

    A slow/failing target may still have in-flight transactions after locust
    stops; lock_timeout + retry keeps the grader's own reset from turning an
    expected capacity failure into a harness error.
    """
    engine = create_engine(database_url, future=True)
    try:
        last_error = None
        for attempt in range(attempts):
            try:
                with engine.begin() as conn:
                    conn.execute(text("SET LOCAL lock_timeout = '5s'"))
                    conn.execute(text("SET LOCAL statement_timeout = '30s'"))
                    conn.execute(text("TRUNCATE TABLE order_items, orders RESTART IDENTITY"))
                    conn.execute(text("UPDATE products SET stock = 10000000"))
                last_error = None
                break
            except Exception as exc:
                last_error = exc
                time.sleep(1.0 + attempt)
        if last_error is not None:
            raise last_error
    finally:
        engine.dispose()
    client = redis.Redis.from_url(redis_url, socket_connect_timeout=2, socket_timeout=2)
    client.flushdb()


def _run_one_round(
    host: str,
    catalog: Dict[str, Any],
    duration: float,
    users: int,
    spawn_rate: int,
    timeout: float,
) -> RoundSample:
    with tempfile.TemporaryDirectory(prefix="locust_csv_") as tmpdir:
        prefix = os.path.join(tmpdir, "stats")
        env = os.environ.copy()
        env["HARBOR_CATALOG_JSON"] = __import__("json").dumps(catalog["products"])
        env["HARBOR_USERS_JSON"] = __import__("json").dumps(catalog["users"])
        command = [
            sys.executable,
            "-m",
            "locust",
            "-f",
            str(_locustfile_path()),
            "--headless",
            "--only-summary",
            "-u",
            str(users),
            "-r",
            str(spawn_rate),
            "-t",
            f"{max(1, int(round(duration)))}s",
            "--host",
            host,
            "--csv",
            prefix,
            "--csv-full-history",
            "--stop-timeout",
            "2",
        ]
        log_path = os.path.join(tmpdir, "locust.log")
        with open(log_path, "w", encoding="utf-8") as log_file:
            proc = subprocess.run(
                command,
                env=env,
                cwd=tmpdir,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                text=True,
                timeout=timeout,
            )
        stats_path = Path(prefix + "_stats.csv")
        if not stats_path.exists():
            tail = Path(log_path).read_text(encoding="utf-8", errors="replace")[-2000:]
            raise RuntimeError(
                f"locust produced no stats CSV (exit={proc.returncode}): {tail}"
            )
        return parse_locust_stats_csv(stats_path.read_text(encoding="utf-8"))


def run_capacity(
    host: str,
    database_url: str,
    redis_url: str,
    thresholds: Thresholds,
    duration_seconds: float,
    users: int,
    spawn_rate: int,
    per_round_timeout: Optional[float] = None,
) -> Dict[str, Any]:
    """Run a warm-up plus `thresholds.rounds` measured locust rounds."""
    catalog = _load_catalog(database_url)
    timeout = per_round_timeout or max(30.0, duration_seconds * 4 + 20)

    reset_round_state(database_url, redis_url)
    warmup_seconds = min(2.0, max(1.0, duration_seconds / 2.0))
    _run_one_round(host, catalog, warmup_seconds, min(users, 20), spawn_rate, timeout)

    samples: List[RoundSample] = []
    started = time.time()
    for round_index in range(thresholds.rounds):
        reset_round_state(database_url, redis_url)
        sample = _run_one_round(host, catalog, duration_seconds, users, spawn_rate, timeout)
        samples.append(sample)
    elapsed = time.time() - started

    result = evaluate_rounds(samples, thresholds)
    result.update(
        {
            "thresholds": {
                "p95_ms_limit": thresholds.p95_ms_limit,
                "rps_min": thresholds.rps_min,
                "error_rate_max_pct": thresholds.error_rate_max_pct,
                "rounds": thresholds.rounds,
            },
            "load": {"duration_seconds": duration_seconds, "users": users, "spawn_rate": spawn_rate},
            "elapsed_seconds": round(elapsed, 2),
        }
    )
    return result
