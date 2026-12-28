"""余额更新与读取服务（参考解）。

修复点：
  * update_balance() 用单条原子 UPDATE（行锁 + 余额下限判断）避免丢失更新。
  * transfer() 按 account_id 升序 SELECT ... FOR UPDATE 锁两行，避免死锁并保证
    转出/转入在同一事务内原子提交。
  * 余额变更提交后调用 cache.invalidate() 标记缓存失效。
"""

from __future__ import annotations

from .models import BalanceSnapshot


class AccountNotFoundError(LookupError):
    """账户不存在。"""


class InsufficientFundsError(ValueError):
    """余额不足。"""


def _read_balance_row(conn, account_id: str):
    with conn.cursor() as cur:
        cur.execute(
            "SELECT balance_cents, version FROM account_balances WHERE account_id = %s",
            (account_id,),
        )
        return cur.fetchone()


def get_balance(conn, account_id: str) -> BalanceSnapshot:
    row = _read_balance_row(conn, account_id)
    if row is None:
        raise AccountNotFoundError(account_id)
    return BalanceSnapshot(account_id, int(row[0]), int(row[1]))


def get_balance_cached(conn, account_id: str, cache=None) -> int:
    """带 epoch 校验的缓存读取；写回缓存时携带读前 epoch。"""
    if cache is None:
        row = _read_balance_row(conn, account_id)
        if row is None:
            raise AccountNotFoundError(account_id)
        return int(row[0])
    epoch = cache.epoch(account_id)
    cached = cache.get(account_id)
    if cached is not None:
        return cached
    row = _read_balance_row(conn, account_id)
    if row is None:
        raise AccountNotFoundError(account_id)
    balance = int(row[0])
    cache.set(account_id, balance, epoch)
    return balance


def update_balance(
    conn, account_id: str, delta_cents: int, cache=None
) -> BalanceSnapshot:
    """原子更新余额：数据库行锁串行化并发写入，负 delta 时校验不透支。"""
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE account_balances
               SET balance_cents = balance_cents + %s,
                   version = version + 1,
                   updated_at = now()
             WHERE account_id = %s
               AND balance_cents + %s >= 0
            RETURNING balance_cents, version
            """,
            (delta_cents, account_id, delta_cents),
        )
        row = cur.fetchone()
        if row is None:
            cur.execute(
                "SELECT 1 FROM account_balances WHERE account_id = %s",
                (account_id,),
            )
            exists = cur.fetchone() is not None
            conn.rollback()
            if not exists:
                raise AccountNotFoundError(account_id)
            raise InsufficientFundsError(account_id)
    conn.commit()
    snapshot = BalanceSnapshot(account_id, int(row[0]), int(row[1]))
    if cache is not None:
        cache.invalidate(account_id)
    return snapshot


def transfer(
    conn, from_account_id: str, to_account_id: str, amount_cents: int, cache=None
) -> None:
    """按 account_id 升序加行锁后原子转账。"""
    if amount_cents <= 0:
        raise ValueError("amount_cents must be positive")
    if from_account_id == to_account_id:
        raise ValueError("from_account_id and to_account_id must differ")
    lock_order = sorted((from_account_id, to_account_id))
    balances: dict[str, int] = {}
    with conn.cursor() as cur:
        for account_id in lock_order:
            cur.execute(
                "SELECT account_id, balance_cents FROM account_balances "
                "WHERE account_id = %s FOR UPDATE",
                (account_id,),
            )
            row = cur.fetchone()
            if row is None:
                conn.rollback()
                raise AccountNotFoundError(account_id)
            balances[row[0]] = int(row[1])
        if balances[from_account_id] < amount_cents:
            conn.rollback()
            raise InsufficientFundsError(from_account_id)
        cur.execute(
            """
            UPDATE account_balances
               SET balance_cents = balance_cents - %s,
                   version = version + 1,
                   updated_at = now()
             WHERE account_id = %s
            """,
            (amount_cents, from_account_id),
        )
        cur.execute(
            """
            UPDATE account_balances
               SET balance_cents = balance_cents + %s,
                   version = version + 1,
                   updated_at = now()
             WHERE account_id = %s
            """,
            (amount_cents, to_account_id),
        )
    conn.commit()
    if cache is not None:
        cache.invalidate(from_account_id)
        cache.invalidate(to_account_id)