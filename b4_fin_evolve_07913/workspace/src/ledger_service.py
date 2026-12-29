"""总账过账服务（基线：仅写 ledger_entry，未联动余额与明细）。

需要演进的三处：
1. 跨模块过账：同一事务内写 ledger_entry、调用 balance_service.apply_delta、
   调用 journal_service.post_journal_lines；
2. 余额行锁并发：依赖 balance_service 的 SELECT ... FOR UPDATE，
   并发 10 轮下余额不丢更新、错误率 <= 5%、P95 等待 <= 500ms；
3. 唯一约束冲突：捕获 db.is_unique_violation，整条事务回滚并抛出 PostingConflict。
"""
from __future__ import annotations

import re

import db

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
    with db.transaction(conn):
        cur = conn.execute(
            "INSERT INTO ledger_entry (voucher_no, account_no, period, amount_cents, direction) "
            "VALUES (%s, %s, %s, %s, %s) RETURNING entry_id",
            (voucher_no, account_no, period, int(amount_cents), direction),
        )
        entry_id = int(cur.fetchone()[0])
        # TODO(task): 调用 balance_service.apply_delta 更新余额（debit 为正、credit 为负）
        # TODO(task): 调用 journal_service.post_journal_lines 写入双分录明细
        # TODO(task): 唯一约束冲突时抛出 PostingConflict 并保证整条事务回滚
        return {
            "entry_id": entry_id,
            "voucher_no": voucher_no,
            "account_no": account_no,
            "period": period,
            "amount_cents": int(amount_cents),
            "direction": direction,
            "balance_cents": None,
            "journal_lines": 0,
        }
