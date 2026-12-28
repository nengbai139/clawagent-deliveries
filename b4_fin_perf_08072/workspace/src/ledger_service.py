"""总账过账与日汇总查询（初始版本）。

缺陷：
  * get_daily_summary() 通过视图 v_account_daily_summary 过滤派生列 post_date，
    导致 PostgreSQL 走全表扫描；V2 迁移也没有建立可用的组合索引。
  * record_ledger() 采用“先查后插”的幂等写入，在并发相同幂等键时会撞唯一约束。
"""

from __future__ import annotations

import time
from datetime import date, datetime, timezone
from uuid import uuid4

from .models import (
    ALLOWED_DIRECTIONS,
    ALLOWED_STATUSES,
    DailySummaryRow,
    LedgerEntry,
)

SUMMARY_SQL = """
SELECT post_date, net_cents, entry_count
FROM v_account_daily_summary
WHERE account_id = %s
  AND post_date BETWEEN %s AND %s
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
    """记录一笔总账分录；相同 idempotency_key 返回已存在记录。"""
    validate_entry(amount_cents, fee_cents, direction, status)
    net_cents = compute_net_cents(amount_cents, fee_cents)
    if posted_at is None:
        posted_at = datetime.now(timezone.utc)
    if idempotency_key is None:
        idempotency_key = f"{batch_id}:{account_id}:{uuid4().hex}"

    with conn.cursor() as cur:
        cur.execute(
            f"SELECT {_ENTRY_COLUMNS} FROM ledger_entries WHERE idempotency_key = %s",
            (idempotency_key,),
        )
        row = cur.fetchone()
        if row is not None:
            return _row_to_entry(row)
        # 模拟入账前的风控/汇率补全步骤，造成“先查后插”的竞态窗口。
        time.sleep(0.01)
        cur.execute(
            """
            INSERT INTO ledger_entries (
                batch_id, account_id, amount_cents, fee_cents,
                direction, status, posted_at, idempotency_key
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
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
        ledger_id = cur.fetchone()[0]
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
    """按日汇总账户在 [start_date, end_date] 内的已过账净额。"""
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