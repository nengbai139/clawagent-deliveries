"""总账服务（参考解）。

修复点：
1. list_statement 改为单条 JOIN 查询，配合 V4 的覆盖索引消除 N+1；
2. transfer 按 account_id 升序加行锁，消除双向并发下的等待环；
3. reconcile_batches 在单事务内回滚半提交批次、清理分录、重算余额并记录 repair log。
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
            SELECT le.entry_id, le.batch_id, le.account_id, ab.account_name,
                   le.entry_type, le.amount_cents, le.posted_at, le.memo
            FROM ledger_entry le
            JOIN account_balance ab ON ab.account_id = le.account_id
            WHERE le.account_id = %s
              AND le.posted_at >= %s
              AND le.posted_at < %s
            ORDER BY le.posted_at DESC, le.entry_id DESC
            LIMIT %s
            """,
            (account_id, start_ts, end_ts, limit),
        )
        raw_rows = cur.fetchall()
    result = []
    for row in raw_rows:
        result.append(
            {
                "entry_id": row[0],
                "batch_id": row[1],
                "account_id": row[2],
                "account_name": row[3],
                "entry_type": row[4],
                "amount_cents": row[5],
                "posted_at": row[6],
                "memo": row[7],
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
    """账户间转账：按 account_id 升序加锁，更新两条余额并写入借贷两条分录。"""
    if from_id == to_id:
        raise InvalidTransfer("from_id and to_id must differ")
    if amount_cents <= 0:
        raise InvalidTransfer("amount_cents must be positive")
    if lock_timeout_ms is None:
        lock_timeout_ms = config.load_settings().lock_timeout_ms
    memo = memo or "transfer"
    first, second = sorted((from_id, to_id))
    try:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL lock_timeout = %s", (f"{lock_timeout_ms}ms",))
            cur.execute(
                "SELECT balance_cents FROM account_balance WHERE account_id = %s FOR UPDATE",
                (first,),
            )
            first_row = cur.fetchone()
            cur.execute(
                "SELECT balance_cents FROM account_balance WHERE account_id = %s FOR UPDATE",
                (second,),
            )
            second_row = cur.fetchone()
            if first_row is None or second_row is None:
                raise InvalidTransfer("unknown account")
            balances = {first: first_row[0], second: second_row[0]}
            from_balance = balances[from_id]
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
    """在单事务内回滚半提交批次、清理分录、重算余额并记录 repair log。"""
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TEMP TABLE b4_broken_batches ON COMMIT DROP AS
                SELECT sb.batch_id,
                       sb.status,
                       sb.total_cents,
                       COALESCE(SUM(CASE WHEN le.entry_type = 'debit' THEN le.amount_cents ELSE 0 END), 0) AS debit_total,
                       COALESCE(SUM(CASE WHEN le.entry_type = 'credit' THEN le.amount_cents ELSE 0 END), 0) AS credit_total
                FROM settlement_batch sb
                LEFT JOIN ledger_entry le ON le.batch_id = sb.batch_id
                WHERE sb.status IN ('processing', 'settled')
                GROUP BY sb.batch_id, sb.status, sb.total_cents
                HAVING COALESCE(SUM(CASE WHEN le.entry_type = 'debit' THEN le.amount_cents ELSE 0 END), 0) <> sb.total_cents
                    OR COALESCE(SUM(CASE WHEN le.entry_type = 'credit' THEN le.amount_cents ELSE 0 END), 0) <> sb.total_cents
                """
            )
            cur.execute("SELECT COUNT(*) FROM b4_broken_batches")
            repaired = cur.fetchone()[0]
            if repaired > 0:
                cur.execute(
                    """
                    INSERT INTO settlement_repair_log (batch_id, action, detail)
                    SELECT batch_id, 'rollback_incomplete_batch',
                           'status=' || status || ',total=' || total_cents
                           || ',debit=' || debit_total || ',credit=' || credit_total
                    FROM b4_broken_batches
                    """
                )
                cur.execute(
                    """
                    DELETE FROM ledger_entry
                    WHERE batch_id IN (SELECT batch_id FROM b4_broken_batches)
                    """
                )
                cur.execute(
                    """
                    UPDATE settlement_batch
                    SET status = 'failed', settled_at = now()
                    WHERE batch_id IN (SELECT batch_id FROM b4_broken_batches)
                    """
                )
            cur.execute(
                """
                UPDATE account_balance ab
                SET balance_cents = ab.opening_balance_cents + COALESCE((
                        SELECT SUM(CASE WHEN le.entry_type = 'credit' THEN le.amount_cents ELSE -le.amount_cents END)
                        FROM ledger_entry le
                        WHERE le.account_id = ab.account_id
                    ), 0),
                    updated_at = now()
                """
            )
            cur.execute("UPDATE settlement_batch SET integrity_checked = TRUE")
        conn.commit()
        return repaired
    except Exception:
        conn.rollback()
        raise
