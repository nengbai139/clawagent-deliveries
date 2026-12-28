"""空提交：仅保留函数签名与占位返回，不实现任何核心逻辑。"""

from __future__ import annotations


def validate_period(period: str) -> str:
    return period


def expected_period(created_at=None) -> str:
    return ""


def is_cross_period(period: str, created_at=None) -> bool:
    return False


def aggregate_by_batch(rows) -> dict[str, int]:
    return {}


def record_entry(conn, *, batch_id: str, account_no: str, amount_cents: int, period: str,
                 created_at=None, trace_id: str | None = None) -> dict:
    return {"status": "skipped"}


def reconcile(conn, *, trace_id: str | None = None, metrics=None) -> dict:
    return {}
