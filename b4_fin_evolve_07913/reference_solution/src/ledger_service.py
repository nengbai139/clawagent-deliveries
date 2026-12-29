"""总账过账服务（参考解）：跨模块过账 + 唯一约束冲突整单回滚。"""
from __future__ import annotations

import re

import balance_service
import db
import journal_service

VALID_DIRECTIONS = ("debit", "credit")
PERIOD_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


class PostingConflict(Exception):
    def __init__(self, reason: str = "unique_constraint_violation"):
        self.reason = reason
        super().__init__(reason)


def _validate(voucher_no, account_no, period, amount_cents, direction) -> None:
    if not voucher_no or not str(voucher_no).strip():
        raise ValueError("voucher_no 不能为空")
    if not account_no or not str(account_no).strip():
        raise ValueError("account_no 不能为空")
    if not PERIOD_RE.match(str(period or "")):
        raise ValueError("period 必须为 YYYY-MM")
    if int(amount_cents) <= 0:
        raise ValueError("amount_cents 必须大于 0")
    if direction not in VALID_DIRECTIONS:
        raise ValueError("direction 必须为 debit 或 credit")


def post_entry(
    conn,
    *,
    voucher_no: str,
    account_no: str,
    period: str,
    amount_cents: int,
    direction: str = "debit",
    counter_account_no: str = "CASH-001",
) -> dict:
    _validate(voucher_no, account_no, period, amount_cents, direction)
    delta = amount_cents if direction == "debit" else -amount_cents
    try:
        with db.transaction(conn):
            cur = conn.execute(
                "INSERT INTO ledger_entry (voucher_no, account_no, period, amount_cents, direction) "
                "VALUES (%s, %s, %s, %s, %s) RETURNING entry_id",
                (voucher_no, account_no, period, int(amount_cents), direction),
            )
            row = cur.fetchone()
            entry_id = int(row[0])
            journal_service.post_journal_lines(conn, entry_id=entry_id, account_no=account_no, period=period, amount_cents=amount_cents, direction=direction, counter_account_no=counter_account_no)
            balance_service.apply_delta(conn, account_no, period, delta)
            new_balance = balance_service.get_balance(conn, account_no, period)
            return {
                "entry_id": entry_id,
                "voucher_no": voucher_no,
                "account_no": account_no,
                "period": period,
                "amount_cents": int(amount_cents),
                "direction": direction,
                "balance_cents": new_balance,
                "journal_lines": 2,
            }
    except Exception as exc:
        if db.is_unique_violation(exc):
            raise PostingConflict("unique_constraint_violation") from exc
        raise
