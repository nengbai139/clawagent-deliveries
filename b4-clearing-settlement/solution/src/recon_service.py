"""对账服务：比对清分记录、结算记录与账户余额，输出差异告警。

差异类型：
- missing_settlement   已标记 settled 的清分记录缺少结算记录
- amount_mismatch      清分金额与结算金额不一致
- orphan_settlement    存在结算记录但清分记录状态不是 settled
- balance_mismatch     账户余额与结算入账合计不一致

每次对账在单事务内先清理本次范围内旧告警，再写入最新告警并返回列表。
"""

from __future__ import annotations

from typing import Any

from config import Settings, load_settings
from txn_lock import run_in_transaction


def reconcile(
    account_id: str | None = None,
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    """执行一次对账，返回差异告警列表（同时持久化到 reconciliation_alerts）。"""
    settings = settings or load_settings()
    return run_in_transaction(lambda cur: _reconcile(cur, account_id), settings)


def _reconcile(cur, account_id: str | None) -> list[dict[str, Any]]:
    alerts: list[dict[str, Any]] = []

    account_filter = ""
    params: tuple[Any, ...] = ()
    if account_id is not None:
        account_filter = " AND c.account_id = %s"
        params = (account_id,)

    cur.execute(
        f"""
        SELECT c.clearing_id, c.account_id, c.amount_cents
        FROM clearing_records c
        LEFT JOIN settlement_records s ON s.clearing_id = c.clearing_id
        WHERE c.status = 'settled' AND s.settlement_id IS NULL{account_filter}
        ORDER BY c.account_id, c.clearing_id
        """,
        params,
    )
    for clearing_id, acc, amount in cur.fetchall():
        alerts.append(
            {
                "account_id": acc,
                "kind": "missing_settlement",
                "clearing_id": int(clearing_id),
                "expected_cents": int(amount),
                "actual_cents": 0,
                "detail": f"clearing {clearing_id} marked settled but no settlement record",
            }
        )

    account_filter = ""
    params = ()
    if account_id is not None:
        account_filter = " AND c.account_id = %s"
        params = (account_id,)

    cur.execute(
        f"""
        SELECT c.clearing_id, c.account_id, c.amount_cents, s.amount_cents
        FROM clearing_records c
        JOIN settlement_records s ON s.clearing_id = c.clearing_id
        WHERE c.amount_cents <> s.amount_cents{account_filter}
        ORDER BY c.account_id, c.clearing_id
        """,
        params,
    )
    for clearing_id, acc, expected, actual in cur.fetchall():
        alerts.append(
            {
                "account_id": acc,
                "kind": "amount_mismatch",
                "clearing_id": int(clearing_id),
                "expected_cents": int(expected),
                "actual_cents": int(actual),
                "detail": (
                    f"clearing amount {int(expected)} != settlement amount {int(actual)}"
                ),
            }
        )

    account_filter = ""
    params = ()
    if account_id is not None:
        account_filter = " AND s.account_id = %s"
        params = (account_id,)

    cur.execute(
        f"""
        SELECT s.clearing_id, s.account_id, s.amount_cents
        FROM settlement_records s
        JOIN clearing_records c ON c.clearing_id = s.clearing_id
        WHERE c.status <> 'settled'{account_filter}
        ORDER BY s.account_id, s.clearing_id
        """,
        params,
    )
    for clearing_id, acc, amount in cur.fetchall():
        alerts.append(
            {
                "account_id": acc,
                "kind": "orphan_settlement",
                "clearing_id": int(clearing_id),
                "expected_cents": 0,
                "actual_cents": int(amount),
                "detail": f"settlement exists for non-settled clearing {clearing_id}",
            }
        )

    balance_filter = ""
    params = ()
    if account_id is not None:
        balance_filter = "WHERE a.account_id = %s"
        params = (account_id,)

    cur.execute(
        f"""
        SELECT a.account_id, a.balance_cents, COALESCE(SUM(s.amount_cents), 0)
        FROM accounts a
        LEFT JOIN settlement_records s ON s.account_id = a.account_id
        {balance_filter}
        GROUP BY a.account_id, a.balance_cents
        HAVING a.balance_cents <> COALESCE(SUM(s.amount_cents), 0)
        ORDER BY a.account_id
        """,
        params,
    )
    for acc, balance_cents, settled_cents in cur.fetchall():
        alerts.append(
            {
                "account_id": acc,
                "kind": "balance_mismatch",
                "clearing_id": None,
                "expected_cents": int(settled_cents),
                "actual_cents": int(balance_cents),
                "detail": (
                    f"account balance {int(balance_cents)} != settled total {int(settled_cents)}"
                ),
            }
        )

    if account_id is not None:
        cur.execute(
            "DELETE FROM reconciliation_alerts WHERE account_id = %s",
            (account_id,),
        )
    else:
        cur.execute("DELETE FROM reconciliation_alerts")

    for alert in alerts:
        cur.execute(
            """
            INSERT INTO reconciliation_alerts
                (account_id, kind, clearing_id, expected_cents, actual_cents, detail)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                alert["account_id"],
                alert["kind"],
                alert["clearing_id"],
                alert["expected_cents"],
                alert["actual_cents"],
                alert["detail"],
            ),
        )
    return alerts
