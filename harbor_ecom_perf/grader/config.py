"""Grader configuration. Every threshold and load parameter is an env var.

Defaults are the values published in harbor_ecom_perf/TASK.md. Changes take
effect on the next grader invocation (no code edit, no reinstall). Rollback
values are the defaults shown in TASK.md §4.
"""
from __future__ import annotations

import os
from pathlib import Path

from .checks.capacity_check import Thresholds

ROOT = Path(__file__).resolve().parents[1]

DEFAULT_DATABASE_URL = "postgresql+psycopg2://harbor:harbor@127.0.0.1:5432/harbor_ecom"
DEFAULT_REDIS_URL = "redis://127.0.0.1:6379/0"
DEFAULT_APP_PORT = 8000

P95_MS_LIMIT_DEFAULT = 500.0
RPS_MIN_DEFAULT = 800.0
ERROR_RATE_MAX_PCT_DEFAULT = 0.1
ROUNDS_DEFAULT = 5
DURATION_SECONDS_DEFAULT = 5.0
USERS_DEFAULT = 100
SPAWN_RATE_DEFAULT = 100
APP_WORKERS_DEFAULT = 3

CATALOG_PRICE_FORMULA = "seed.sql: 1000 + ((product_id * 137) % 5000)"


def _float_env(name: str, default: float) -> float:
    raw = os.getenv(name)
    return default if raw is None or raw == "" else float(raw)


def _int_env(name: str, default: int) -> int:
    raw = os.getenv(name)
    return default if raw is None or raw == "" else int(raw)


def database_url() -> str:
    return os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)


def redis_url() -> str:
    return os.getenv("REDIS_URL", DEFAULT_REDIS_URL)


def app_port() -> int:
    return _int_env("HARBOR_APP_PORT", DEFAULT_APP_PORT)


def thresholds_from_env() -> Thresholds:
    return Thresholds(
        p95_ms_limit=_float_env("HARBOR_P95_MS_LIMIT", P95_MS_LIMIT_DEFAULT),
        rps_min=_float_env("HARBOR_RPS_MIN", RPS_MIN_DEFAULT),
        error_rate_max_pct=_float_env("HARBOR_ERROR_RATE_MAX_PCT", ERROR_RATE_MAX_PCT_DEFAULT),
        rounds=_int_env("HARBOR_ROUNDS", ROUNDS_DEFAULT),
    )


def duration_seconds() -> float:
    return _float_env("HARBOR_DURATION_SECONDS", DURATION_SECONDS_DEFAULT)


def users() -> int:
    return _int_env("HARBOR_USERS", USERS_DEFAULT)


def spawn_rate() -> int:
    return _int_env("HARBOR_SPAWN_RATE", SPAWN_RATE_DEFAULT)


def app_workers() -> int:
    """Uvicorn worker processes (env HARBOR_APP_WORKERS, default 3)."""
    return _int_env("HARBOR_APP_WORKERS", APP_WORKERS_DEFAULT)
