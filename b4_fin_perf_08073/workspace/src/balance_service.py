"""余额读写与缓存（基线缺陷）。

缺陷：
  - apply_delta 用「SELECT 旧值 -> Python 计算 -> UPDATE 绝对值」的非加锁
    读改写，高并发下会丢失更新；
  - 余额变更后没有失效缓存，事务提交后读缓存会拿到旧余额。
"""
from __future__ import annotations

from cache import balance_cache_key
from db import ConnectionWrapper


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
            "SELECT balance_cents FROM account_balance "
            "WHERE account_no = %s AND period = %s",
            (account_no, period),
        )
        row = cur.fetchone()
        if row is None:
            new_balance = int(delta)
            cur.execute(
                "INSERT INTO account_balance (account_no, period, balance_cents) "
                "VALUES (%s, %s, %s)",
                (account_no, period, new_balance),
            )
        else:
            new_balance = int(row[0]) + int(delta)
            cur.execute(
                "UPDATE account_balance SET balance_cents = %s, "
                "updated_at = CURRENT_TIMESTAMP "
                "WHERE account_no = %s AND period = %s",
                (new_balance, account_no, period),
            )
    return new_balance
