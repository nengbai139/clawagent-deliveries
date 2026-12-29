"""结算批次故障注入器（订单 17004 场景夹具）。

本模块只负责“复现故障”：模拟一次结算提交在写到一半时进程崩溃——
批次状态已落库为 processing、部分借贷分录已提交、余额已按全额扣款，
但剩余分录和状态更新丢失。它不是待修复的生产服务，参考解也不会覆盖它；
判分测试用它制造新的半提交批次，再验证 ledger_service.reconcile_batches 能原子修复。
"""

from __future__ import annotations

import sys
from pathlib import Path

WORKSPACE_DIR = Path(__file__).resolve().parent
if str(WORKSPACE_DIR) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_DIR))


def simulate_crash_mid_batch(
    conn,
    batch_id: str,
    from_account_id: str,
    to_account_id: str,
    total_cents: int,
    committed_cents: int,
    batch_reference: str | None = None,
) -> dict:
    """制造一个半提交结算批次并返回写入摘要。

    committed_cents < total_cents：只写入 committed_cents 的借贷分录，
    但转出账户余额按 total_cents 扣减（模拟未入账的幽灵扣款）。
    """
    if total_cents <= 0 or committed_cents < 0 or committed_cents > total_cents:
        raise ValueError("invalid amounts")
    batch_reference = batch_reference or f"CRASH-{batch_id}"

    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO settlement_batch
                (batch_id, batch_reference, from_account_id, to_account_id,
                 status, total_cents, entry_count, created_at, settled_at)
            VALUES (%s, %s, %s, %s, 'processing', %s, 4, now(), NULL)
            """,
            (batch_id, batch_reference, from_account_id, to_account_id, total_cents),
        )
    conn.commit()  # 半提交点 1：批次状态已提交

    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO ledger_entry (batch_id, account_id, entry_type, amount_cents, posted_at, memo)
            VALUES (%s, %s, 'debit', %s, now(), 'simulated partial debit')
            """,
            (batch_id, from_account_id, committed_cents),
        )
        cur.execute(
            """
            INSERT INTO ledger_entry (batch_id, account_id, entry_type, amount_cents, posted_at, memo)
            VALUES (%s, %s, 'credit', %s, now(), 'simulated partial credit')
            """,
            (batch_id, to_account_id, committed_cents),
        )
    conn.commit()  # 半提交点 2：部分分录已提交

    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE account_balance
            SET balance_cents = balance_cents - %s,
                version = version + 1,
                updated_at = now()
            WHERE account_id = %s
            """,
            (total_cents, from_account_id),
        )
        cur.execute(
            """
            UPDATE account_balance
            SET balance_cents = balance_cents + %s,
                version = version + 1,
                updated_at = now()
            WHERE account_id = %s
            """,
            (committed_cents, to_account_id),
        )
    conn.commit()  # 半提交点 3：余额已改，剩余分录/批次状态丢失

    return {
        "batch_id": batch_id,
        "total_cents": total_cents,
        "committed_cents": committed_cents,
        "phantom_cents": total_cents - committed_cents,
        "status": "processing",
    }
