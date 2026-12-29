"""财务中台过账服务。"""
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


def _insert_entry(conn, voucher_no: str, account_no: str, period: str,
                  amount_cents: int, direction: str) -> int:
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO ledger_entry (voucher_no, account_no, period, amount_cents, direction) "
            "VALUES (%s, %s, %s, %s, %s) "
            "ON CONFLICT (voucher_no) DO NOTHING RETURNING entry_id",
            (voucher_no, account_no, period, amount_cents, direction),
        )
        row = cur.fetchone()
    if row is None:
        raise PostingConflict("duplicate_voucher_no")
    return int(row[0])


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
    entry_id = _insert_entry(conn, voucher_no, account_no, period, amount_cents, direction)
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
    """批量过账：同事务内按 (account_no, period) 聚合 delta，每个余额行只更新一次。"""
    if not entries:
        return []
    # 先整体校验，避免写入一半才发现非法入参。
    for entry in entries:
        _validate(
            entry["voucher_no"],
            entry["account_no"],
            entry["period"],
            entry["amount_cents"],
            entry["direction"],
        )

    staged = []
    deltas: dict[tuple[str, str], int] = {}
    for entry in entries:
        voucher_no = entry["voucher_no"]
        account_no = entry["account_no"]
        period = entry["period"]
        amount_cents = entry["amount_cents"]
        direction = entry["direction"]
        entry_id = _insert_entry(conn, voucher_no, account_no, period, amount_cents, direction)
        delta = amount_cents if direction == "debit" else -amount_cents
        key = (account_no, period)
        deltas[key] = deltas.get(key, 0) + delta
        staged.append((entry, entry_id))

    balances: dict[tuple[str, str], int] = {}
    for key, delta in deltas.items():
        account_no, period = key
        balances[key] = balance_service.apply_delta(
            conn, account_no, period, delta, cache=cache
        )

    results = []
    for entry, entry_id in staged:
        key = (entry["account_no"], entry["period"])
        results.append(
            {
                "entry_id": entry_id,
                "voucher_no": entry["voucher_no"],
                "account_no": entry["account_no"],
                "period": entry["period"],
                "amount_cents": entry["amount_cents"],
                "direction": entry["direction"],
                "balance_cents": balances[key],
            }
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
