"""本地缓存（模拟 Redis）：TTL + 手动失效，线程安全。

判分与本地复核均使用本模块，不需要真实 Redis。
"""
from __future__ import annotations

import threading
import time
from typing import Callable


def balance_cache_key(account_no: str, period: str) -> str:
    return f"balance:{account_no}:{period}"


class LocalCache:
    """带 TTL 的进程内键值缓存。"""

    def __init__(self, ttl_seconds: float = 30.0, clock: Callable[[], float] | None = None):
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be > 0")
        self.ttl_seconds = float(ttl_seconds)
        self._clock = clock or time.monotonic
        self._data: dict[str, tuple[object, float]] = {}
        self._lock = threading.Lock()
        self.stats = {"hits": 0, "misses": 0, "sets": 0, "invalidations": 0, "expirations": 0}

    def get(self, key: str):
        now = self._clock()
        with self._lock:
            item = self._data.get(key)
            if item is None:
                self.stats["misses"] += 1
                return None
            value, expires_at = item
            if expires_at <= now:
                del self._data[key]
                self.stats["expirations"] += 1
                self.stats["misses"] += 1
                return None
            self.stats["hits"] += 1
            return value

    def set(self, key: str, value, ttl_seconds: float | None = None) -> None:
        ttl = self.ttl_seconds if ttl_seconds is None else float(ttl_seconds)
        if ttl <= 0:
            raise ValueError("ttl must be > 0")
        expires_at = self._clock() + ttl
        with self._lock:
            self._data[key] = (value, expires_at)
            self.stats["sets"] += 1

    def invalidate(self, key: str) -> bool:
        with self._lock:
            existed = self._data.pop(key, None) is not None
            self.stats["invalidations"] += 1
            return existed

    def clear(self) -> None:
        with self._lock:
            self._data.clear()
