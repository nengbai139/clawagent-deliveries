"""领域数据模型（不可变 dataclass；当前实现使用 psycopg2 原生 SQL）。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

ALLOWED_DIRECTIONS = ("credit", "debit")
ALLOWED_STATUSES = ("posted", "pending", "void")


@dataclass(frozen=True)
class LedgerEntry:
    ledger_id: int
    batch_id: str
    account_id: str
    amount_cents: int
    fee_cents: int
    net_cents: int
    direction: str
    status: str
    idempotency_key: str


@dataclass(frozen=True)
class DailySummaryRow:
    post_date: date
    net_cents: int
    entry_count: int


@dataclass(frozen=True)
class BalanceSnapshot:
    account_id: str
    balance_cents: int
    version: int