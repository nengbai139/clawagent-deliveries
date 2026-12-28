"""Shared Redis client factory (reference solution caches inventory here)."""
from __future__ import annotations

from functools import lru_cache

import redis

from .config import get_redis_url


@lru_cache(maxsize=1)
def get_redis() -> redis.Redis:
    return redis.Redis.from_url(
        get_redis_url(),
        decode_responses=True,
        socket_connect_timeout=2,
        socket_timeout=2,
        health_check_interval=30,
    )


@lru_cache(maxsize=1)
def get_raw_redis() -> redis.Redis:
    """Binary-safe client used by Lua scripts (no decode_responses)."""
    return redis.Redis.from_url(
        get_redis_url(),
        decode_responses=False,
        socket_connect_timeout=2,
        socket_timeout=2,
        health_check_interval=30,
    )
