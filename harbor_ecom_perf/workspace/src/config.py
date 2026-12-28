"""Central runtime configuration read from environment variables.

Every tunable value is read once from the environment; no threshold lives in
the request path. Changes take effect after restarting the uvicorn process.
"""
from __future__ import annotations

import os

DEFAULT_DATABASE_URL = "postgresql+psycopg2://harbor:harbor@127.0.0.1:5432/harbor_ecom"
DEFAULT_REDIS_URL = "redis://127.0.0.1:6379/0"


def get_database_url() -> str:
    return os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)


def get_redis_url() -> str:
    return os.getenv("REDIS_URL", DEFAULT_REDIS_URL)


def get_int_env(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    value = int(raw)
    if value <= 0:
        raise ValueError(f"{name} must be a positive integer, got {value!r}")
    return value
