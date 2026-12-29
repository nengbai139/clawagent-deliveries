"""财务中台过账服务（基线缺陷）。

缺陷：
  - 慢查询：list_recent_entries 拉全量账户+期间流水后在 Python 里排序切片，
    叠加 migrations/V2__add_balance_index.sql 缺少 (account_no, period, created_at)
    联合索引 ⇒ 数据量增大后 P95 明显退化；
  - 唯一约束：重复凭证直接抛出驱动异常，未转换为 PostingConflict；
  - 批量过账 post_entries 逐条调用 post_entry（N 次余额读写）。
"""
from __future__ import annotations

from models import DIRECTIONS, PERIOD_PATTERN

import balance_service


class PostingConflict(Exception):
    """过账唯一约束冲突（整条事务应回滚）。"""

    def __init__(self, reason: str = "unique_constraint_violation"):
        super().__init__(reason)
        self.reason = reason


def _validate(voucher_no: str, account_no: str, period: str, amount_cents: int, direction: str) -> None:
    if not voucher_no or not isinstance(voucher_no, str):
        raise ValueError("voucher_no must be a non-empty string")
    if not account_no or not isinstance(account_no, str):
        raise ValueError("account_no must be a non-empty string")
    if not isinstance(period, str) or PERIOD_PATTERN.fullmatch(period) is None:
        raise ValueError("period must match YYYY-MM")
    if not isinstance(amount_cents, int) or isinstance(amount_cents, bool) or amount_cents <= 0:
        raise ValueError("amount_cents must be a positive integer")
    if direction not in DIRECTIONS:
        raise ValueError("direction must be debit or credit")


def post_entry(
    conn,
    voucher_no: str,
    account_no: str,
    period: str,
    amount_cents: int,
    direction: str,
    cache=None,
) -> dict:
    _validate(voucher_no, account_no, period, amount_cents, direction)
    delta = amount_cents if direction == "debit" else -amount_cents
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO ledger_entry (voucher_no, account_no, period, amount_cents, direction) "
            "VALUES (%s, %s, %s, %s, %s) RETURNING entry_id",
            (voucher_no, account_no, period, amount_cents, direction),
        )
        row = cur.fetchone()
        entry_id = int(row[0])
    new_balance = balance_service.apply_delta(conn, account_no, period, delta, cache=cache)
    return {
        "entry_id": entry_id,
        "voucher_no": voucher_no,
        "account_no": account_no,
        "period": period,
        "amount_cents": amount_cents,
        "direction": direction,
        "balance_cents": new_balance,
    }


def post_entries(conn, entries: list[dict], cache=None) -> list[dict]:
    """批量过账（基线：逐条调用 post_entry，每条各查一次余额）。"""
    results = []
    for entry in entries:
        results.append(
            post_entry(
                conn,
                entry["voucher_no"],
                entry["account_no"],
                entry["period"],
                entry["amount_cents"],
                entry["direction"],
                cache=cache,
            )
        )
    return results


def list_recent_entries(
    conn,
    account_no: str,
    period: str,
    limit: int = 50,
) -> list[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT entry_id, voucher_no, account_no, period, amount_cents, "
            "direction, created_at FROM ledger_entry "
            "WHERE account_no = %s AND period = %s",
            (account_no, period),
        )
        rows = cur.fetchall()
    rows = sorted(rows, key=lambda r: (r[6], r[0]), reverse=True)
    return [
        {
            "entry_id": int(r[0]),
            "voucher_no": r[1],
            "account_no": r[2],
            "period": r[3],
            "amount_cents": int(r[4]),
            "direction": r[5],
            "created_at": r[6],
        }
        for r in rows[: int(limit)]
    ]
