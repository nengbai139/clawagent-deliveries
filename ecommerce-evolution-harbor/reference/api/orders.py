"""订单创建、状态机流转与审计事件；所有写操作在单事务内完成。"""

from __future__ import annotations

from typing import Any

from .db import Database, Transaction
from .errors import (
    DuplicateOrderError,
    InvalidTransitionError,
    OrderNotFoundError,
    ValidationError,
)
from .inventory import _for_update, _release_in_tx, _reserve_in_tx
from .validation import normalize_timestamp, require_int, require_non_empty_str

VALID_STATUSES = ("pending", "paid", "shipped", "cancelled")
ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    "pending": frozenset({"paid", "cancelled"}),
    "paid": frozenset({"shipped", "cancelled"}),
    "shipped": frozenset(),
    "cancelled": frozenset(),
}


def _order_to_public(row: dict[str, Any]) -> dict[str, Any]:
    qty = int(row["qty"])
    unit_price_cents = int(row["unit_price_cents"])
    return {
        "order_id": row["order_id"],
        "sku_id": row["sku_id"],
        "qty": qty,
        "unit_price_cents": unit_price_cents,
        "total_price_cents": qty * unit_price_cents,
        "status": row["status"],
        "created_at": row["created_at"],
    }


def _event_to_public(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "order_id": row["order_id"],
        "event_seq": int(row["event_seq"]),
        "from_status": row["from_status"],
        "to_status": row["to_status"],
        "actor": row["actor"],
        "occurred_at": row["occurred_at"],
    }


def _append_event(
    tx: Transaction,
    *,
    order_id: str,
    from_status: str | None,
    to_status: str,
    actor: str,
    occurred_at: str,
) -> dict[str, Any]:
    """在已锁定订单行的写事务内追加下一序号事件（MAX+1 在锁内计算，无并发竞争）。"""
    row = tx.fetchone(
        "SELECT COALESCE(MAX(event_seq), 0) + 1 AS next_seq "
        "FROM order_events WHERE order_id = ?",
        (order_id,),
    )
    if row is None:  # 聚合查询总会返回一行；防御性分支
        raise ValidationError("failed to allocate event_seq")
    event_seq = int(row["next_seq"])
    tx.execute(
        "INSERT INTO order_events "
        "(order_id, event_seq, from_status, to_status, actor, occurred_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (order_id, event_seq, from_status, to_status, actor, occurred_at),
    )
    return {
        "order_id": order_id,
        "event_seq": event_seq,
        "from_status": from_status,
        "to_status": to_status,
        "actor": actor,
        "occurred_at": occurred_at,
    }


def create_order(
    db: Database,
    order_id: str,
    sku_id: str,
    qty: int,
    unit_price_cents: int,
    created_at: str | None = None,
) -> dict[str, Any]:
    """新建 `pending` 订单并落一条 `NULL -> pending` 审计事件（同事务）。"""
    order_id = require_non_empty_str(order_id, "order_id")
    sku_id = require_non_empty_str(sku_id, "sku_id")
    qty = require_int(qty, "qty", min_value=1)
    unit_price_cents = require_int(unit_price_cents, "unit_price_cents", min_value=0)
    timestamp = normalize_timestamp(created_at, "created_at")

    order = {
        "order_id": order_id,
        "sku_id": sku_id,
        "qty": qty,
        "unit_price_cents": unit_price_cents,
        "status": "pending",
        "created_at": timestamp,
    }
    with db.transaction() as tx:
        existing = tx.fetchone("SELECT order_id FROM orders WHERE order_id = ?", (order_id,))
        if existing is not None:
            raise DuplicateOrderError(f"order {order_id!r} already exists")
        tx.execute(
            "INSERT INTO orders "
            "(order_id, sku_id, qty, unit_price_cents, status, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (order_id, sku_id, qty, unit_price_cents, "pending", timestamp),
        )
        _append_event(
            tx,
            order_id=order_id,
            from_status=None,
            to_status="pending",
            actor="system",
            occurred_at=timestamp,
        )
    return _order_to_public(order)


def transition_order(
    db: Database,
    order_id: str,
    to_status: str,
    actor: str = "system",
    occurred_at: str | None = None,
) -> dict[str, Any]:
    """执行一次状态迁移：加订单行锁、校验状态机、必要时预占/释放库存、写事件。"""
    order_id = require_non_empty_str(order_id, "order_id")
    require_non_empty_str(to_status, "to_status")
    if to_status not in VALID_STATUSES:
        raise ValidationError(f"unknown status: {to_status!r}")
    actor = require_non_empty_str(actor, "actor")
    timestamp = normalize_timestamp(occurred_at, "occurred_at")

    with db.transaction() as tx:
        row = tx.fetchone(
            "SELECT order_id, sku_id, qty, unit_price_cents, status, created_at "
            "FROM orders WHERE order_id = ?" + _for_update(db),
            (order_id,),
        )
        if row is None:
            raise OrderNotFoundError(f"order {order_id!r} does not exist")
        from_status = row["status"]
        if to_status not in ALLOWED_TRANSITIONS[from_status]:
            raise InvalidTransitionError(
                f"order {order_id!r} cannot move from {from_status!r} to {to_status!r}"
            )

        if to_status == "paid":
            _reserve_in_tx(
                db,
                tx,
                order_id=order_id,
                sku_id=row["sku_id"],
                qty=int(row["qty"]),
                occurred_at=timestamp,
            )
        elif from_status == "paid" and to_status == "cancelled":
            _release_in_tx(
                db,
                tx,
                order_id=order_id,
                sku_id=row["sku_id"],
                occurred_at=timestamp,
            )

        changed = tx.execute(
            "UPDATE orders SET status = ? WHERE order_id = ? AND status = ?",
            (to_status, order_id, from_status),
        )
        if changed != 1:
            raise OrderNotFoundError(f"order {order_id!r} disappeared during transition")

        event = _append_event(
            tx,
            order_id=order_id,
            from_status=from_status,
            to_status=to_status,
            actor=actor,
            occurred_at=timestamp,
        )

    updated = dict(row)
    updated["status"] = to_status
    result = _order_to_public(updated)
    result["event"] = event
    return result


def get_order(db: Database, order_id: str) -> dict[str, Any] | None:
    order_id = require_non_empty_str(order_id, "order_id")
    with db.transaction(write=False) as tx:
        row = tx.fetchone(
            "SELECT order_id, sku_id, qty, unit_price_cents, status, created_at "
            "FROM orders WHERE order_id = ?",
            (order_id,),
        )
    return _order_to_public(row) if row is not None else None


def list_order_events(db: Database, order_id: str) -> list[dict[str, Any]]:
    order_id = require_non_empty_str(order_id, "order_id")
    with db.transaction(write=False) as tx:
        rows = tx.fetchall(
            "SELECT order_id, event_seq, from_status, to_status, actor, occurred_at "
            "FROM order_events WHERE order_id = ? ORDER BY event_seq ASC",
            (order_id,),
        )
    return [_event_to_public(row) for row in rows]
