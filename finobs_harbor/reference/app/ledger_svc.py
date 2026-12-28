"""财务中台对账服务参考解：账期校验 + 重复批次拒绝 + 结构化日志 + 指标埋点。"""

from __future__ import annotations

import re
import time
from collections.abc import Iterable, Mapping
from datetime import date, datetime, timezone

import psycopg

from app import observe

PERIOD_RE = re.compile(r"^[0-9]{4}-(0[1-9]|1[0-2])$")

REASON_INVALID_PERIOD = "invalid_period"
REASON_CROSS_PERIOD = "cross_period"
REASON_DUPLICATE_BATCH = "duplicate_batch"
REASON_INVALID_BATCH = "invalid_batch"


def validate_period(period: str) -> str:
    """校验账期格式 YYYY-MM（月份 01-12），非法时抛出 ValueError。"""
    if not isinstance(period, str) or not PERIOD_RE.fullmatch(period):
        raise ValueError(f"invalid period: {period!r}")
    return period


def expected_period(created_at: datetime | date | str | None) -> str:
    """按 created_at 的 UTC 月份推导应有账期。"""
    if created_at is None:
        moment = datetime.now(timezone.utc)
    elif isinstance(created_at, str):
        moment = datetime.fromisoformat(created_at)
    elif isinstance(created_at, datetime):
        moment = created_at
    elif isinstance(created_at, date):
        moment = datetime(created_at.year, created_at.month, created_at.day, tzinfo=timezone.utc)
    else:
        raise TypeError(f"unsupported created_at type: {type(created_at)!r}")
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    else:
        moment = moment.astimezone(timezone.utc)
    return moment.strftime("%Y-%m")


def is_cross_period(period: str, created_at: datetime | date | str | None) -> bool:
    return period != expected_period(created_at)


def aggregate_by_batch(rows: Iterable[Mapping[str, object]]) -> dict[str, int]:
    """按 batch_id 聚合 amount_cents。"""
    totals: dict[str, int] = {}
    for row in rows:
        batch_id = str(row["batch_id"])
        amount = int(row["amount_cents"])  # type: ignore[arg-type]
        totals[batch_id] = totals.get(batch_id, 0) + amount
    return totals


def _reject(
    batch_id: str,
    reason: str,
    *,
    trace_id: str,
    started: float,
    event: str = "reconciliation.rejected",
) -> dict:
    duration_ms = (time.perf_counter() - started) * 1000.0
    observe.log_event(
        event,
        trace_id=trace_id,
        duration_ms=duration_ms,
        level="WARNING",
        batch_id=batch_id,
        reason=reason,
    )
    return {
        "status": "rejected",
        "batch_id": batch_id,
        "reason": reason,
        "trace_id": trace_id,
        "duration_ms": round(duration_ms, 3),
    }


def record_entry(
    conn: psycopg.Connection,
    *,
    batch_id: str,
    account_no: str,
    amount_cents: int,
    period: str,
    created_at: datetime | date | str | None = None,
    trace_id: str | None = None,
) -> dict:
    """写入单个账务批次；跨期/重复批次拒绝并写结构化日志。"""
    trace = trace_id or observe.new_trace_id()
    started = time.perf_counter()
    if not isinstance(batch_id, str) or not batch_id.strip():
        return _reject(
            str(batch_id),
            REASON_INVALID_BATCH,
            trace_id=trace,
            started=started,
            event="ledger_entry.rejected",
        )
    try:
        validate_period(period)
    except ValueError:
        return _reject(
            batch_id,
            REASON_INVALID_PERIOD,
            trace_id=trace,
            started=started,
            event="ledger_entry.rejected",
        )
    effective_created = created_at if created_at is not None else datetime.now(timezone.utc)
    if is_cross_period(period, effective_created):
        return _reject(
            batch_id,
            REASON_CROSS_PERIOD,
            trace_id=trace,
            started=started,
            event="ledger_entry.rejected",
        )

    reason: str | None = None
    entry_id: int | None = None
    try:
        with conn.transaction():
            existing = conn.execute(
                "SELECT entry_id FROM ledger_entry WHERE batch_id = %s FOR UPDATE",
                (batch_id,),
            ).fetchone()
            if existing is not None:
                reason = REASON_DUPLICATE_BATCH
            else:
                inserted = conn.execute(
                    """
                    INSERT INTO ledger_entry
                        (batch_id, account_no, amount_cents, period, created_at)
                    VALUES (%s, %s, %s, %s, %s)
                    RETURNING entry_id
                    """,
                    (batch_id, account_no, int(amount_cents), period, effective_created),
                ).fetchone()
                assert inserted is not None
                entry_id = int(inserted[0])
    except psycopg.errors.UniqueViolation:
        reason = REASON_DUPLICATE_BATCH

    if reason is not None:
        return _reject(
            batch_id,
            reason,
            trace_id=trace,
            started=started,
            event="ledger_entry.rejected",
        )

    duration_ms = (time.perf_counter() - started) * 1000.0
    observe.log_event(
        "ledger_entry.accepted",
        trace_id=trace,
        duration_ms=duration_ms,
        batch_id=batch_id,
        entry_id=entry_id,
        amount_cents=int(amount_cents),
    )
    return {
        "status": "accepted",
        "batch_id": batch_id,
        "entry_id": entry_id,
        "amount_cents": int(amount_cents),
        "trace_id": trace,
        "duration_ms": round(duration_ms, 3),
    }


def reconcile(
    conn: psycopg.Connection,
    *,
    trace_id: str | None = None,
    metrics: observe.ReconcileMetrics | None = None,
) -> dict:
    """对账主流程：读取 ledger_raw，按 batch_id 分组校验后写入 ledger_entry。"""
    trace = trace_id or observe.new_trace_id()
    recorder = metrics if metrics is not None else observe.METRICS
    started = time.perf_counter()

    raw_rows = conn.execute(
        """
        SELECT raw_id, batch_id, account_no, amount_cents, period, created_at
        FROM ledger_raw
        ORDER BY raw_id
        """
    ).fetchall()

    grouped: dict[str, list[tuple]] = {}
    for row in raw_rows:
        grouped.setdefault(str(row[1]), []).append(row)

    accepted_batches: list[str] = []
    rejected_batches: list[dict] = []
    accepted_amount_cents = 0

    for batch_id in sorted(grouped):
        rows = grouped[batch_id]
        if len(rows) > 1:
            rejected_batches.append({"batch_id": batch_id, "reason": REASON_DUPLICATE_BATCH})
            _reject(batch_id, REASON_DUPLICATE_BATCH, trace_id=trace, started=started)
            continue
        _raw_id, _batch_id, account_no, amount_cents, period, created_at = rows[0]
        outcome = record_entry(
            conn,
            batch_id=batch_id,
            account_no=account_no,
            amount_cents=int(amount_cents),
            period=period,
            created_at=created_at,
            trace_id=trace,
        )
        if outcome["status"] == "accepted":
            accepted_batches.append(batch_id)
            accepted_amount_cents += int(amount_cents)
        else:
            rejected_batches.append({"batch_id": batch_id, "reason": outcome["reason"]})

    duration_ms = (time.perf_counter() - started) * 1000.0
    total_batches = len(grouped)
    failed_batches = len(rejected_batches)
    run_error_rate = observe.compute_error_rate(failed_batches, total_batches)
    snapshot = recorder.record(duration_ms, failed=failed_batches, total=total_batches)
    observe.log_event(
        "reconciliation.completed",
        trace_id=trace,
        duration_ms=duration_ms,
        total_batches=total_batches,
        accepted_batches=accepted_batches,
        rejected_batches=rejected_batches,
        accepted_amount_cents=accepted_amount_cents,
        error_rate=run_error_rate,
        p95_ms=snapshot["p95_ms"],
    )
    return {
        "trace_id": trace,
        "total_batches": total_batches,
        "accepted_batches": accepted_batches,
        "rejected_batches": rejected_batches,
        "accepted_count": len(accepted_batches),
        "rejected_count": failed_batches,
        "accepted_amount_cents": accepted_amount_cents,
        "error_rate": run_error_rate,
        "p95_ms": snapshot["p95_ms"],
        "duration_ms": round(duration_ms, 3),
    }
