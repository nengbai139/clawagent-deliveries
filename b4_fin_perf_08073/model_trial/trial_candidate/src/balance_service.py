"""余额读写与缓存。"""
from __future__ import annotations

from cache import balance_cache_key
from db import ConnectionWrapper, after_commit


def get_balance(conn: ConnectionWrapper, account_no: str, period: str, cache=None) -> int:
    key = balance_cache_key(account_no, period)
    if cache is not None:
        cached = cache.get(key)
        if cached is not None:
            return int(cached)
    with conn.cursor() as cur:
        cur.execute(
            "SELECT balance_cents FROM account_balance "
            "WHERE account_no = %s AND period = %s",
            (account_no, period),
        )
        row = cur.fetchone()
    value = int(row[0]) if row is not None else 0
    if cache is not None:
        cache.set(key, str(value))
    return value


def apply_delta(
    conn: ConnectionWrapper,
    account_no: str,
    period: str,
    delta: int,
    cache=None,
) -> int:
    # 1) 确保余额行存在（并发安全）；2) 行锁读取当前值；3) 事务内更新。
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO account_balance (account_no, period, balance_cents) "
            "VALUES (%s, %s, 0) "
            "ON CONFLICT (account_no, period) DO NOTHING",
            (account_no, period),
        )
        cur.execute(
            "SELECT balance_cents FROM account_balance "
            "WHERE account_no = %s AND period = %s FOR UPDATE",
            (account_no, period),
        )
        row = cur.fetchone()
        current = int(row[0]) if row is not None else 0
        new_balance = current + int(delta)
        cur.execute(
            "UPDATE account_balance SET balance_cents = %s, "
            "updated_at = CURRENT_TIMESTAMP "
            "WHERE account_no = %s AND period = %s",
            (new_balance, account_no, period),
        )
    if cache is not None:
        key = balance_cache_key(account_no, period)
        after_commit(conn, lambda k=key, c=cache: c.invalidate(k))
    return new_balance
