"""清分服务：扫描待清分订单 -> 按账户加行锁汇总 -> 批量写清分记录。

并发与容量要点：
- 订单用 FOR UPDATE SKIP LOCKED 选取，多个 worker 不会抢到同一订单；
- 同一账户的行锁按 account_id 排序获取，同账户写操作串行化且无死锁；
- clearing_records.order_id 唯一约束保证订单最多生成一条清分记录。
"""

from __future__ import annotations

from typing import Any

from psycopg2.extras import execute_values

from config import Settings, load_settings
from txn_lock import lock_accounts, run_in_transaction


def clear_pending_orders(
    batch_size: int | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """处理一批待清分订单，返回 {orders_cleared, total_cents, accounts}。"""
    settings = settings or load_settings()
    size = settings.clearing_batch_size if batch_size is None else int(batch_size)
    if size <= 0:
        raise ValueError("batch_size must be positive")
    return run_in_transaction(lambda cur: _clear_batch(cur, size), settings)


def _clear_batch(cur, batch_size: int) -> dict[str, Any]:
    cur.execute(
        """
        SELECT order_id, account_id, amount_cents
        FROM orders
        WHERE status = 'pending'
        ORDER BY account_id, order_id
        LIMIT %s
        FOR UPDATE SKIP LOCKED
        """,
        (batch_size,),
    )
    orders = cur.fetchall()
    if not orders:
        return {"orders_cleared": 0, "total_cents": 0, "accounts": {}}

    account_ids = [row[1] for row in orders]
    # 按账户排序加行锁：同一账户的并发清分在此串行化。
    lock_accounts(cur, account_ids)

    values = [
        (row[0], row[1], int(row[2]))
        for row in orders
    ]
    inserted = execute_values(
        cur,
        """
        INSERT INTO clearing_records (order_id, account_id, amount_cents)
        VALUES %s
        ON CONFLICT (order_id) DO NOTHING
        RETURNING order_id, account_id, amount_cents
        """,
        values,
        page_size=100,
        fetch=True,
    )
    inserted = [(row[0], row[1], int(row[2])) for row in inserted]
    if not inserted:
        return {"orders_cleared": 0, "total_cents": 0, "accounts": {}}

    cleared_order_ids = [row[0] for row in inserted]
    cur.execute(
        """
        UPDATE orders
        SET status = 'cleared'
        WHERE order_id = ANY(%s) AND status = 'pending'
        """,
        (cleared_order_ids,),
    )

    accounts: dict[str, dict[str, int]] = {}
    for _order_id, account_id, amount_cents in inserted:
        bucket = accounts.setdefault(
            account_id, {"orders": 0, "amount_cents": 0}
        )
        bucket["orders"] += 1
        bucket["amount_cents"] += amount_cents
    return {
        "orders_cleared": len(inserted),
        "total_cents": sum(amount for _o, _a, amount in inserted),
        "accounts": {key: accounts[key] for key in sorted(accounts)},
    }
