"""财务中台对账服务（故障基线版本）。

已知故障：
- 不校验 period 与 created_at 是否同一账期（跨期错账会直接入账）；
- 对重复 batch_id 只做 ON CONFLICT DO NOTHING 静默跳过；
- 没有结构化日志、没有 trace_id / duration_ms、没有错误率与 P95 指标；
- record_entry 没有并发冲突处理，也没有账期校验。
"""

from __future__ import annotations

import psycopg


def record_entry(
    conn: psycopg.Connection,
    *,
    batch_id: str,
    account_no: str,
    amount_cents: int,
    period: str,
    created_at=None,
    trace_id: str | None = None,
) -> dict:
    cur = conn.execute(
        """
        INSERT INTO ledger_entry (batch_id, account_no, amount_cents, period, created_at)
        VALUES (%s, %s, %s, %s, COALESCE(%s, now()))
        ON CONFLICT (batch_id) DO NOTHING
        RETURNING entry_id
        """,
        (batch_id, account_no, int(amount_cents), period, created_at),
    )
    row = cur.fetchone()
    if row is None:
        return {"status": "skipped", "batch_id": batch_id}
    return {"status": "accepted", "batch_id": batch_id, "entry_id": int(row[0])}


def reconcile(conn: psycopg.Connection, *, trace_id: str | None = None, metrics=None) -> dict:
    rows = conn.execute(
        """
        SELECT raw_id, batch_id, account_no, amount_cents, period, created_at
        FROM ledger_raw
        ORDER BY raw_id
        """
    ).fetchall()
    accepted = 0
    skipped = 0
    for row in rows:
        outcome = record_entry(
            conn,
            batch_id=str(row[1]),
            account_no=str(row[2]),
            amount_cents=int(row[3]),
            period=str(row[4]),
            created_at=row[5],
            trace_id=trace_id,
        )
        if outcome["status"] == "accepted":
            accepted += 1
        else:
            skipped += 1
    return {"accepted": accepted, "skipped": skipped}
