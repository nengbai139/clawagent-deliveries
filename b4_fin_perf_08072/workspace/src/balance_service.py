"""余额更新与读取服务（初始版本）。

缺陷：
  * update_balance() 先在 Python 中读余额，等待一段“风控计算”后再写回，
    并发下发生丢失更新（lost update）。
  * transfer() 连续调用两次 update_balance()，缺少按固定顺序加行锁，既非原子
    也可能在双向并发转账时产生不一致。
  * update_balance() 不通知缓存失效。
"""

from __future__ import annotations

import time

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
    """带缓存的余额读取；cache 为 None 时直接读库。"""
    if cache is not None:
        cached = cache.get(account_id)
        if cached is not None:
            return cached
    row = _read_balance_row(conn, account_id)
    if row is None:
        raise AccountNotFoundError(account_id)
    balance = int(row[0])
    if cache is not None:
        cache.set(account_id, balance)
    return balance


def update_balance(
    conn, account_id: str, delta_cents: int, cache=None
) -> BalanceSnapshot:
    """把 delta_cents 累加到账户余额（负数为扣减）。"""
    row = _read_balance_row(conn, account_id)
    if row is None:
        raise AccountNotFoundError(account_id)
    current_balance, current_version = int(row[0]), int(row[1])
    # 模拟读后写之间的风控/费用计算耗时 —— 这是丢失更新的竞态窗口。
    time.sleep(0.005)
    new_balance = current_balance + delta_cents
    if new_balance < 0:
        conn.rollback()
        raise InsufficientFundsError(account_id)
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE account_balances
               SET balance_cents = %s,
                   version = %s,
                   updated_at = now()
             WHERE account_id = %s
            """,
            (new_balance, current_version + 1, account_id),
        )
    conn.commit()
    return BalanceSnapshot(account_id, new_balance, current_version + 1)


def transfer(
    conn, from_account_id: str, to_account_id: str, amount_cents: int, cache=None
) -> None:
    """从 from_account_id 转账 amount_cents 到 to_account_id。"""
    if amount_cents <= 0:
        raise ValueError("amount_cents must be positive")
    if from_account_id == to_account_id:
        raise ValueError("from_account_id and to_account_id must differ")
    update_balance(conn, from_account_id, -amount_cents, cache=cache)
    update_balance(conn, to_account_id, amount_cents, cache=cache)