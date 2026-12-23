"""TTL / LRU 缓存容量与边界行为。"""

from __future__ import annotations


class FakeClock:
    def __init__(self, start: float = 0.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def test_cache_is_configured_from_settings(solution, settings):
    cache = solution.cache_layer.TTLCache()
    assert cache.ttl_seconds == settings.cache_ttl_seconds
    assert cache.max_entries == settings.cache_max_entries


def test_cache_hit_miss_and_exact_ttl_boundary(solution, settings):
    cache_mod = solution.cache_layer
    clock = FakeClock()
    cache = cache_mod.TTLCache(
        ttl_seconds=settings.cache_ttl_seconds,
        max_entries=settings.cache_max_entries,
        clock=clock,
    )
    cache.set("patient:1", {"id": 1})
    assert cache.get("patient:1") == {"id": 1}
    assert cache.hits == 1
    assert cache.misses == 0

    clock.advance(settings.cache_ttl_seconds)
    assert cache.get("patient:1") is cache_mod.CACHE_MISS
    assert cache.misses == 1
    assert len(cache) == 0


def test_cache_expires_after_ttl_not_before(solution, settings):
    clock = FakeClock()
    cache = solution.cache_layer.TTLCache(
        ttl_seconds=settings.cache_ttl_seconds,
        max_entries=settings.cache_max_entries,
        clock=clock,
    )
    cache.set("k", "v")
    clock.advance(settings.cache_ttl_seconds - 0.001)
    assert cache.get("k") == "v"
    clock.advance(0.001)
    assert cache.get("k") is solution.cache_layer.CACHE_MISS


def test_cache_ttl_zero_disables_caching(solution):
    cache = solution.cache_layer.TTLCache(ttl_seconds=0, max_entries=16)
    cache.set("k", "v")
    assert len(cache) == 0  # TTL=0 表示关闭缓存：根本不写入
    assert cache.get("k") is solution.cache_layer.CACHE_MISS
    assert len(cache) == 0


def test_cache_lru_eviction_bounds_capacity(solution):
    cache = solution.cache_layer.TTLCache(ttl_seconds=30, max_entries=3)
    cache.set("a", 1)
    cache.set("b", 2)
    cache.set("c", 3)
    assert cache.get("a") == 1  # refresh a
    cache.set("d", 4)  # evicts b (least recently used)
    assert len(cache) == 3
    assert cache.get("b") is solution.cache_layer.CACHE_MISS
    assert cache.get("a") == 1
    assert cache.get("c") == 3
    assert cache.get("d") == 4
    assert cache.evictions == 1


def test_cache_invalidate_and_clear(solution):
    cache = solution.cache_layer.TTLCache(ttl_seconds=30, max_entries=8)
    cache.set("k1", 1)
    cache.set("k2", 2)
    cache.invalidate("k1")
    assert cache.get("k1") is solution.cache_layer.CACHE_MISS
    assert cache.get("k2") == 2
    cache.clear()
    assert len(cache) == 0
