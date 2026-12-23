"""高频读路径的有界 TTL + LRU 缓存。

- TTL 来自 task.config（默认 30s，EMR_CACHE_TTL_SECONDS=0 表示关闭缓存）；
- 容量上限来自 EMR_CACHE_MAX_ENTRIES（默认 1024），超出按 LRU 淘汰；
- 时钟可注入，便于测试 TTL 边界与过期行为。
"""

from __future__ import annotations

import time
from collections import OrderedDict
from typing import Any, Callable

from task.config import load_settings

CACHE_MISS = object()


class TTLCache:
    def __init__(
        self,
        ttl_seconds: float | None = None,
        max_entries: int | None = None,
        clock: Callable[[], float] | None = None,
    ) -> None:
        settings = load_settings()
        self.ttl_seconds = (
            settings.cache_ttl_seconds if ttl_seconds is None else ttl_seconds
        )
        self.max_entries = (
            settings.cache_max_entries if max_entries is None else max_entries
        )
        self._clock = clock or time.monotonic
        self._entries: OrderedDict[str, tuple[float, Any]] = OrderedDict()
        self.hits = 0
        self.misses = 0
        self.evictions = 0

    def get(self, key: str) -> Any:
        entry = self._entries.get(key)
        if entry is None:
            self.misses += 1
            return CACHE_MISS
        expires_at, value = entry
        if expires_at <= self._clock():
            del self._entries[key]
            self.misses += 1
            return CACHE_MISS
        self._entries.move_to_end(key)
        self.hits += 1
        return value

    def set(self, key: str, value: Any) -> None:
        if self.ttl_seconds <= 0 or self.max_entries <= 0:
            return
        self._entries[key] = (self._clock() + self.ttl_seconds, value)
        self._entries.move_to_end(key)
        while len(self._entries) > self.max_entries:
            self._entries.popitem(last=False)
            self.evictions += 1

    def invalidate(self, key: str) -> None:
        self._entries.pop(key, None)

    def clear(self) -> None:
        self._entries.clear()

    def __len__(self) -> int:
        return len(self._entries)

    def stats(self) -> dict[str, int]:
        return {
            "hits": self.hits,
            "misses": self.misses,
            "evictions": self.evictions,
            "entries": len(self._entries),
            "max_entries": self.max_entries,
        }
