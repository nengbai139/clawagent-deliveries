"""基线试做：没有实现缓存，所有读取都回源数据库。"""

from __future__ import annotations

CACHE_MISS = object()


class TTLCache:
    def __init__(self, ttl_seconds=None, max_entries=None, clock=None) -> None:
        self.ttl_seconds = ttl_seconds
        self.max_entries = max_entries
        self.hits = 0
        self.misses = 0
        self.evictions = 0

    def get(self, key: str):
        self.misses += 1
        return CACHE_MISS

    def set(self, key: str, value) -> None:
        return None

    def invalidate(self, key: str) -> None:
        return None

    def clear(self) -> None:
        return None

    def __len__(self) -> int:
        return 0

    def stats(self) -> dict[str, int]:
        return {
            "hits": self.hits,
            "misses": self.misses,
            "evictions": self.evictions,
            "entries": 0,
            "max_entries": self.max_entries or 0,
        }
