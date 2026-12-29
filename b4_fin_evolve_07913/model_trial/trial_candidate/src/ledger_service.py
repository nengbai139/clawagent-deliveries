"""总账过账服务：同一事务内写总账、余额与借贷明细。

- 跨模块过账：同一事务内写 ledger_entry、调用 journal_service.post_journal_lines、
  调用 balance_service.apply_delta 并读回最新余额；
- 余额行锁并发：余额更新位于事务内，依赖 balance_service 的 SELECT ... FOR UPDATE；
- 唯一约束冲突：捕获 db.is_unique_violation，整条事务回滚并抛出 PostingConflict。
"""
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
    if voucher_no is None or not str(voucher_no).strip():
        raise ValueError("voucher_no 不能为空")
    if account_no is None or not str(account_no).strip():
        raise ValueError("account_no 不能为空")
    if period is None or not PERIOD_RE.fullmatch(str(period)):
        raise ValueError("period 必须为 YYYY-MM")
    if isinstance(amount_cents, bool):
        raise ValueError("amount_cents 必须为整数")
    try:
        amount = int(amount_cents)
    except (TypeError, ValueError):
        raise ValueError("amount_cents 必须为整数") from None
    if isinstance(amount_cents, float) and not amount_cents.is_integer():
        raise ValueError("amount_cents 必须为整数")
    if amount <= 0:
        raise ValueError("amount_cents 必须大于 0")
    if direction not in VALID_DIRECTIONS:
        raise ValueError("direction 必须为 debit 或 credit")


def _journal_line_count(line_ids) -> int:
    if line_ids is None:
        return 2
    try:
        return len(line_ids)
    except TypeError:
        return int(line_ids)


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
    amount = int(amount_cents)
    delta_cents = amount if direction == "debit" else -amount

    try:
        with db.transaction(conn):
            cur = conn.execute(
                "INSERT INTO ledger_entry (voucher_no, account_no, period, amount_cents, direction) "
                "VALUES (%s, %s, %s, %s, %s) RETURNING entry_id",
                (voucher_no, account_no, period, amount, direction),
            )
            row = cur.fetchone()
            entry_id = int(row[0])

            line_ids = journal_service.post_journal_lines(
                conn,
                entry_id=entry_id,
                account_no=account_no,
                period=period,
                amount_cents=amount,
                direction=direction,
                counter_account_no=counter_account_no,
            )

            balance_service.apply_delta(conn, account_no, period, delta_cents)
            balance_cents = balance_service.get_balance(conn, account_no, period)

            result = {
                "entry_id": entry_id,
                "voucher_no": voucher_no,
                "account_no": account_no,
                "period": period,
                "amount_cents": amount,
                "direction": direction,
                "balance_cents": int(balance_cents),
                "journal_lines": _journal_line_count(line_ids),
            }
        return result
    except Exception as exc:
        if db.is_unique_violation(exc):
            raise PostingConflict("unique_constraint_violation") from exc
        raise
