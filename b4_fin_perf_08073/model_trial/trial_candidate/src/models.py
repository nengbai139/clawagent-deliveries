"""财务中台性能与容量工程 · 数据模型常量（无 ORM，纯 SQL 契约）。

表结构定义在 workspace/migrations/V1__init.sql：
  - ledger_entry(voucher_no UNIQUE, account_no, period, amount_cents, direction, created_at)
  - account_balance(account_no, period, balance_cents, UNIQUE(account_no, period))
"""
from __future__ import annotations

import re
from dataclasses import dataclass

TABLES = ("ledger_entry", "account_balance")
DIRECTIONS = ("debit", "credit")
PERIOD_PATTERN = re.compile(r"^\d{4}-\d{2}$")

LEDGER_COLUMNS = (
    "entry_id",
    "voucher_no",
    "account_no",
    "period",
    "amount_cents",
    "direction",
    "created_at",
)


@dataclass(frozen=True)
class PostingRequest:
    """一条待过账凭证。"""

    voucher_no: str
    account_no: str
    period: str
    amount_cents: int
    direction: str
