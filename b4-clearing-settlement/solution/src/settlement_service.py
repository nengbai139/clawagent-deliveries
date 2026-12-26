"""结算服务：对清分记录发起结算，幂等键与唯一约束共同拒发重复请求。

并发与容量要点：
- 先按 clearing_id 升序对清分记录加 FOR UPDATE 行锁，再锁定涉及账户；
- settlement_records.clearing_id 与 idempotency_key 双唯一约束兜底；
- 同一清分记录被并发结算时只有一个事务成功，余额只入账一次。
"""

from __future__ import annotations

from typing import Any

import psycopg2.errors

from config import Settings, load_settings
from txn_lock import (
    DuplicateSettlementError,
    lock_accounts,
    run_in_transaction,
)


def settle_clearing(
    clearing_id: int,
    idempotency_key: str,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """结算单条清分记录；重复请求抛出 DuplicateSettlementError。"""
    if not isinstance(clearing_id, int) or clearing_id <= 0:
        raise ValueError("clearing_id must be a positive integer")
    if not idempotency_key or not str(idempotency_key).strip():
        raise ValueError("idempotency_key must not be empty")
    settings = settings or load_settings()
    return run_in_transaction(
        lambda cur: _settle(cur, clearing_id, str(idempotency_key)), settings
    )


def _settle(cur, clearing_id: int, idempotency_key: str) -> dict[str, Any]:
    cur.execute(
        """
        SELECT clearing_id, account_id, amount_cents, status
        FROM clearing_records
        WHERE clearing_id = %s
        FOR UPDATE
        """,
        (clearing_id,),
    )
    row = cur.fetchone()
    if row is None:
        raise LookupError(f"unknown clearing_id: {clearing_id}")
    _cid, account_id, amount_cents, status = row
    amount_cents = int(amount_cents)
    if status != "pending":
        raise DuplicateSettlementError(
            f"clearing {clearing_id} already settled (status={status})"
        )

    cur.execute(
        "SELECT settlement_id FROM settlement_records WHERE idempotency_key = %s",
        (idempotency_key,),
    )
    if cur.fetchone() is not None:
        raise DuplicateSettlementError(
            f"idempotency_key already used: {idempotency_key}"
        )

    lock_accounts(cur, [account_id])

    try:
        cur.execute(
            """
            INSERT INTO settlement_records
                (idempotency_key, clearing_id, account_id, amount_cents)
            VALUES (%s, %s, %s, %s)
            RETURNING settlement_id
            """,
            (idempotency_key, clearing_id, account_id, amount_cents),
        )
    except psycopg2.errors.UniqueViolation as exc:
        raise DuplicateSettlementError(
            f"duplicate settlement rejected by unique constraint: clearing={clearing_id}"
        ) from exc
    settlement_id = cur.fetchone()[0]

    cur.execute(
        "UPDATE clearing_records SET status = 'settled' WHERE clearing_id = %s",
        (clearing_id,),
    )
    cur.execute(
        """
        UPDATE accounts
        SET balance_cents = balance_cents + %s,
            updated_at = now()
        WHERE account_id = %s
        """,
        (amount_cents, account_id),
    )
    return {
        "settlement_id": int(settlement_id),
        "clearing_id": clearing_id,
        "account_id": account_id,
        "amount_cents": amount_cents,
    }
