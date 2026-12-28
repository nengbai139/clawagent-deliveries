"""总账过账与日汇总查询（参考解）。

修复点：
  * SUMMARY_SQL 直接查 ledger_entries，用 posted_at 的半开区间谓词命中
    V2 迁移建立的 (account_id, posted_at DESC) 部分索引。
  * record_ledger() 用 INSERT ... ON CONFLICT (idempotency_key) DO NOTHING
    再按幂等键回读，并发相同幂等键不再抛唯一约束错误。
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from uuid import uuid4

from .models import (
    ALLOWED_DIRECTIONS,
    ALLOWED_STATUSES,
    DailySummaryRow,
    LedgerEntry,
)

SUMMARY_SQL = """
SELECT
    (posted_at AT TIME ZONE 'UTC')::date AS post_date,
    SUM(
        CASE
            WHEN direction = 'credit' THEN amount_cents - fee_cents
            ELSE -(amount_cents - fee_cents)
        END
    )::bigint AS net_cents,
    COUNT(*)::bigint AS entry_count
FROM ledger_entries
WHERE account_id = %s
  AND status = 'posted'
  AND posted_at >= ((%s::date)::timestamp AT TIME ZONE 'UTC')
  AND posted_at < (((%s::date) + 1)::timestamp AT TIME ZONE 'UTC')
GROUP BY (posted_at AT TIME ZONE 'UTC')::date
ORDER BY post_date
"""

_ENTRY_COLUMNS = (
    "ledger_id, batch_id, account_id, amount_cents, fee_cents, "
    "direction, status, idempotency_key"
)


def compute_net_cents(amount_cents: int, fee_cents: int) -> int:
    """净入账金额：入账金额扣减手续费（借贷方向由调用方决定符号）。"""
    return amount_cents - fee_cents


def validate_entry(
    amount_cents: int,
    fee_cents: int,
    direction: str,
    status: str,
) -> None:
    if amount_cents <= 0:
        raise ValueError("amount_cents must be positive")
    if fee_cents < 0:
        raise ValueError("fee_cents must be non-negative")
    if fee_cents > amount_cents:
        raise ValueError("fee_cents cannot exceed amount_cents")
    if direction not in ALLOWED_DIRECTIONS:
        raise ValueError(f"invalid direction: {direction!r}")
    if status not in ALLOWED_STATUSES:
        raise ValueError(f"invalid status: {status!r}")


def _row_to_entry(row) -> LedgerEntry:
    return LedgerEntry(
        ledger_id=row[0],
        batch_id=row[1],
        account_id=row[2],
        amount_cents=row[3],
        fee_cents=row[4],
        net_cents=compute_net_cents(row[3], row[4]),
        direction=row[5],
        status=row[6],
        idempotency_key=row[7],
    )


def record_ledger(
    conn,
    batch_id: str,
    account_id: str,
    amount_cents: int,
    fee_cents: int = 0,
    direction: str = "credit",
    status: str = "posted",
    posted_at: datetime | None = None,
    idempotency_key: str | None = None,
) -> LedgerEntry:
    """记录一笔总账分录；相同 idempotency_key 并发写入只落一行。"""
    validate_entry(amount_cents, fee_cents, direction, status)
    net_cents = compute_net_cents(amount_cents, fee_cents)
    if posted_at is None:
        posted_at = datetime.now(timezone.utc)
    if idempotency_key is None:
        idempotency_key = f"{batch_id}:{account_id}:{uuid4().hex}"

    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO ledger_entries (
                batch_id, account_id, amount_cents, fee_cents,
                direction, status, posted_at, idempotency_key
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (idempotency_key) DO NOTHING
            RETURNING ledger_id
            """,
            (
                batch_id,
                account_id,
                amount_cents,
                fee_cents,
                direction,
                status,
                posted_at,
                idempotency_key,
            ),
        )
        inserted = cur.fetchone()
        if inserted is None:
            cur.execute(
                f"SELECT {_ENTRY_COLUMNS} FROM ledger_entries WHERE idempotency_key = %s",
                (idempotency_key,),
            )
            row = cur.fetchone()
            if row is None:
                conn.rollback()
                raise RuntimeError(
                    f"idempotent ledger row vanished for key {idempotency_key}"
                )
            conn.commit()
            return _row_to_entry(row)
        ledger_id = inserted[0]
    conn.commit()
    return LedgerEntry(
        ledger_id=ledger_id,
        batch_id=batch_id,
        account_id=account_id,
        amount_cents=amount_cents,
        fee_cents=fee_cents,
        net_cents=net_cents,
        direction=direction,
        status=status,
        idempotency_key=idempotency_key,
    )


def get_daily_summary(
    conn, account_id: str, start_date: date, end_date: date
) -> list[DailySummaryRow]:
    """按日汇总账户在 [start_date, end_date] 内的已过账净额（索引范围扫描）。"""
    with conn.cursor() as cur:
        cur.execute(SUMMARY_SQL, (account_id, start_date, end_date))
        rows = cur.fetchall()
    return [
        DailySummaryRow(
            post_date=row[0],
            net_cents=int(row[1]),
            entry_count=int(row[2]),
        )
        for row in rows
    ]