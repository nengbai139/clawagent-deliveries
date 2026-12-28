"""余额缓存一致性判分测试（3 项）。"""

from __future__ import annotations

import psycopg2

from helpers import seed_accounts


def test_cache_invalidated_after_update_balance(migrated_db):
    import src.balance_service as balance_service
    from src.cache import BalanceCache

    dsn = migrated_db["dsn"]
    seed_accounts(dsn, {"ACC-CACHE": 1_000})
    cache = BalanceCache()
    conn = psycopg2.connect(dsn)
    try:
        assert balance_service.get_balance_cached(conn, "ACC-CACHE", cache=cache) == 1_000
        balance_service.update_balance(conn, "ACC-CACHE", 500, cache=cache)
        assert balance_service.get_balance_cached(conn, "ACC-CACHE", cache=cache) == 1_500
        balance_service.update_balance(conn, "ACC-CACHE", -200, cache=cache)
        assert balance_service.get_balance_cached(conn, "ACC-CACHE", cache=cache) == 1_300
    finally:
        conn.close()


def test_cache_invalidate_discards_entry_and_rejects_stale_epoch():
    from src.cache import BalanceCache

    cache = BalanceCache()
    epoch = cache.epoch("ACC-EPOCH")
    cache.set("ACC-EPOCH", 1_000, epoch)
    assert cache.get("ACC-EPOCH") == 1_000

    cache.invalidate("ACC-EPOCH")
    assert cache.get("ACC-EPOCH") is None

    stale_epoch = cache.epoch("ACC-EPOCH")
    cache.set("ACC-EPOCH", 999, stale_epoch)
    cache.invalidate("ACC-EPOCH")
    # 迟到的读请求拿着旧 epoch 回填缓存，必须被拒绝。
    cache.set("ACC-EPOCH", 999, stale_epoch)
    assert cache.get("ACC-EPOCH") is None

    current_epoch = cache.epoch("ACC-EPOCH")
    cache.set("ACC-EPOCH", 1_234, current_epoch)
    assert cache.get("ACC-EPOCH") == 1_234


def test_cache_repeated_updates_never_serve_stale_balance(migrated_db):
    import src.balance_service as balance_service
    from src.cache import BalanceCache

    dsn = migrated_db["dsn"]
    seed_accounts(dsn, {"ACC-REPEAT": 0})
    cache = BalanceCache()
    conn = psycopg2.connect(dsn)
    try:
        for step in range(1, 6):
            balance_service.update_balance(conn, "ACC-REPEAT", 100, cache=cache)
            assert (
                balance_service.get_balance_cached(conn, "ACC-REPEAT", cache=cache)
                == step * 100
            )
    finally:
        conn.close()