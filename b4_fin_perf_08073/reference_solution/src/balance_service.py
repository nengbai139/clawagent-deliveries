"""余额读写与缓存（参考解）。

修复点：
  - apply_delta 先 ON CONFLICT DO NOTHING 确保余额行存在，再用
    SELECT ... FOR UPDATE 对 (account_no, period) 行加行锁，串行化并发
    读改写，随后原地累加并写回；
  - 余额变更登记 db.after_commit 回调，事务提交后才失效缓存。
"""
from __future__ import annotations

from cache import balance_cache_key
from db import ConnectionWrapper

import db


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
        old_balance = int(row[0]) if row is not None else 0
        new_balance = old_balance + int(delta)
        cur.execute(
            "UPDATE account_balance SET balance_cents = %s, "
            "updated_at = CURRENT_TIMESTAMP "
            "WHERE account_no = %s AND period = %s",
            (new_balance, account_no, period),
        )
    if cache is not None:
        key = balance_cache_key(account_no, period)
        db.after_commit(conn, lambda: cache.invalidate(key))
    return new_balance
