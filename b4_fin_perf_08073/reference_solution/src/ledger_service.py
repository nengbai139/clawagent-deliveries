"""财务中台过账服务（参考解）。

修复点：
  - 幂等/唯一约束：INSERT ... ON CONFLICT (voucher_no) DO NOTHING RETURNING，
    未返回行时抛 PostingConflict（由外层事务整体回滚）；
  - 批量过账：同事务内按 (account_no, period) 聚合 delta，每个余额行只做一次
    FOR UPDATE 更新，消除 N+1；
  - 慢查询：list_recent_entries 用 SQL ORDER BY ... LIMIT 走
    (account_no, period, created_at DESC, entry_id DESC) 联合索引。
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


def _signed_delta(amount_cents: int, direction: str) -> int:
    if direction == "debit":
        return amount_cents
    return -amount_cents


def _duplicate_conflict() -> None:
    raise PostingConflict("duplicate_voucher")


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
    delta = _signed_delta(amount_cents, direction)
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO ledger_entry (voucher_no, account_no, period, amount_cents, direction) "
            "VALUES (%s, %s, %s, %s, %s) "
            "ON CONFLICT (voucher_no) DO NOTHING RETURNING entry_id",
            (voucher_no, account_no, period, amount_cents, direction),
        )
        row = cur.fetchone()
        if row is None:
            _duplicate_conflict()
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
    """批量过账：同事务内聚合每个 (account_no, period) 的 delta，只更新一次余额。"""
    validated = []
    deltas: dict[tuple[str, str], int] = {}
    with conn.cursor() as cur:
        for entry in entries:
            voucher_no = entry["voucher_no"]
            account_no = entry["account_no"]
            period = entry["period"]
            amount_cents = entry["amount_cents"]
            direction = entry["direction"]
            _validate(voucher_no, account_no, period, amount_cents, direction)
            delta = _signed_delta(amount_cents, direction)
            cur.execute(
                "INSERT INTO ledger_entry (voucher_no, account_no, period, amount_cents, direction) "
                "VALUES (%s, %s, %s, %s, %s) "
                "ON CONFLICT (voucher_no) DO NOTHING RETURNING entry_id",
                (voucher_no, account_no, period, amount_cents, direction),
            )
            row = cur.fetchone()
            if row is None:
                _duplicate_conflict()
            deltas[(account_no, period)] = deltas.get((account_no, period), 0) + delta
            validated.append(
                {
                    "entry_id": int(row[0]),
                    "voucher_no": voucher_no,
                    "account_no": account_no,
                    "period": period,
                    "amount_cents": amount_cents,
                    "direction": direction,
                }
            )
    balances = {
        key: balance_service.apply_delta(conn, key[0], key[1], delta, cache=cache)
        for key, delta in deltas.items()
    }
    for item in validated:
        item["balance_cents"] = balances[(item["account_no"], item["period"])]
    return validated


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
            "WHERE account_no = %s AND period = %s "
            "ORDER BY created_at DESC, entry_id DESC LIMIT %s",
            (account_no, period, int(limit)),
        )
        rows = cur.fetchall()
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
        for r in rows
    ]
