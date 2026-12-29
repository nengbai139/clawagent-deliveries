"""总账服务（故障版本）。

注入的三类运行时缺陷：
1. list_statement 采用 N+1 查询：每条分录再查一次 account_balance；
2. transfer 按调用方传入的顺序加行锁，高并发双向转账时互相等待直至 lock_timeout；
3. reconcile_batches 只把 processing 批次改成 settled，不清理半提交分录、不重算余额。
"""

from __future__ import annotations

import sys
from pathlib import Path

WORKSPACE_DIR = Path(__file__).resolve().parent
if str(WORKSPACE_DIR) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_DIR))

import config  # noqa: E402


class InsufficientFunds(ValueError):
    """转出账户余额不足。"""


class InvalidTransfer(ValueError):
    """转账参数非法。"""


def list_statement(conn, account_id: str, start_ts, end_ts, limit: int | None = None):
    """查询账户在时间窗内的分录明细（含账户名）。"""
    if limit is None:
        limit = config.load_settings().slow_query_limit
    if limit <= 0:
        return []
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT entry_id, batch_id, account_id, entry_type,
                   amount_cents, posted_at, memo
            FROM ledger_entry
            WHERE account_id = %s
              AND posted_at >= %s
              AND posted_at < %s
            ORDER BY posted_at DESC, entry_id DESC
            LIMIT %s
            """,
            (account_id, start_ts, end_ts, limit),
        )
        raw_rows = cur.fetchall()
        result = []
        for row in raw_rows:
            # 缺陷：逐行再查账户名（N+1）
            cur.execute(
                "SELECT account_name FROM account_balance WHERE account_id = %s",
                (row[2],),
            )
            account_name = cur.fetchone()[0]
            result.append(
                {
                    "entry_id": row[0],
                    "batch_id": row[1],
                    "account_id": row[2],
                    "account_name": account_name,
                    "entry_type": row[3],
                    "amount_cents": row[4],
                    "posted_at": row[5],
                    "memo": row[6],
                }
            )
        return result


def transfer(
    conn,
    from_id: str,
    to_id: str,
    amount_cents: int,
    memo: str | None = None,
    lock_timeout_ms: int | None = None,
):
    """账户间转账：更新两条余额并写入借贷两条总账分录。"""
    if from_id == to_id:
        raise InvalidTransfer("from_id and to_id must differ")
    if amount_cents <= 0:
        raise InvalidTransfer("amount_cents must be positive")
    if lock_timeout_ms is None:
        lock_timeout_ms = config.load_settings().lock_timeout_ms
    memo = memo or "transfer"
    try:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL lock_timeout = %s", (f"{lock_timeout_ms}ms",))
            # 缺陷：按调用方传入顺序加锁，双向并发时形成等待环
            cur.execute(
                "SELECT balance_cents FROM account_balance WHERE account_id = %s FOR UPDATE",
                (from_id,),
            )
            row = cur.fetchone()
            if row is None:
                raise InvalidTransfer(f"unknown account: {from_id}")
            from_balance = row[0]
            cur.execute(
                "SELECT balance_cents FROM account_balance WHERE account_id = %s FOR UPDATE",
                (to_id,),
            )
            row = cur.fetchone()
            if row is None:
                raise InvalidTransfer(f"unknown account: {to_id}")
            if from_balance < amount_cents:
                raise InsufficientFunds("insufficient balance")
            cur.execute(
                """
                UPDATE account_balance
                SET balance_cents = balance_cents - %s,
                    version = version + 1,
                    updated_at = now()
                WHERE account_id = %s
                """,
                (amount_cents, from_id),
            )
            cur.execute(
                """
                UPDATE account_balance
                SET balance_cents = balance_cents + %s,
                    version = version + 1,
                    updated_at = now()
                WHERE account_id = %s
                """,
                (amount_cents, to_id),
            )
            cur.execute(
                """
                INSERT INTO ledger_entry (batch_id, account_id, entry_type, amount_cents, posted_at, memo)
                VALUES (NULL, %s, 'debit', %s, now(), %s)
                """,
                (from_id, amount_cents, memo),
            )
            cur.execute(
                """
                INSERT INTO ledger_entry (batch_id, account_id, entry_type, amount_cents, posted_at, memo)
                VALUES (NULL, %s, 'credit', %s, now(), %s)
                """,
                (to_id, amount_cents, memo),
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def reconcile_batches(conn) -> int:
    """对账修复入口（故障版本：只改状态，不修复分录与余额）。"""
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE settlement_batch SET status = 'settled', settled_at = now() "
            "WHERE status = 'processing'"
        )
        repaired = cur.rowcount
    conn.commit()
    return repaired
