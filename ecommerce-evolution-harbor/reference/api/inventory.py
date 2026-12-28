"""库存预占与释放：行锁（PostgreSQL `SELECT ... FOR UPDATE` / SQLite `BEGIN IMMEDIATE`）
+ 唯一约束 `(order_id, sku_id)` 双重保证不超卖、不重复预占。
"""

from __future__ import annotations

from typing import Any

from .db import Database, Transaction
from .errors import (
    InsufficientStockError,
    InventoryInvariantError,
    InventoryNotFoundError,
    OrderNotFoundError,
    ReservationConflictError,
    ValidationError,
)
from .validation import normalize_timestamp, require_int, require_non_empty_str


def _for_update(db: Database) -> str:
    # SQLite 没有行级 FOR UPDATE；由 BEGIN IMMEDIATE 在事务开始时取得整库写锁。
    return " FOR UPDATE" if db.dialect == "postgresql" else ""


def _inventory_to_public(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "sku_id": row["sku_id"],
        "available_qty": int(row["available_qty"]),
        "reserved_qty": int(row["reserved_qty"]),
        "updated_at": row["updated_at"],
    }


def _reservation_to_public(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "reservation_id": row["reservation_id"],
        "order_id": row["order_id"],
        "sku_id": row["sku_id"],
        "qty": int(row["qty"]),
        "status": row["status"],
        "reserved_at": row["reserved_at"],
        "released_at": row["released_at"],
    }


def _reserve_in_tx(
    db: Database,
    tx: Transaction,
    *,
    order_id: str,
    sku_id: str,
    qty: int,
    occurred_at: str,
) -> dict[str, Any]:
    """调用方必须已经处于写事务中，并已锁定对应订单行。"""
    existing = tx.fetchone(
        "SELECT reservation_id, status FROM inventory_reservations "
        "WHERE order_id = ? AND sku_id = ?" + _for_update(db),
        (order_id, sku_id),
    )
    if existing is not None:
        raise ReservationConflictError(
            f"order {order_id!r} already has a reservation for sku {sku_id!r}"
        )

    inventory = tx.fetchone(
        "SELECT sku_id, available_qty, reserved_qty, updated_at FROM sku_inventory "
        "WHERE sku_id = ?" + _for_update(db),
        (sku_id,),
    )
    if inventory is None:
        raise InventoryNotFoundError(f"no inventory row for sku {sku_id!r}")
    available = int(inventory["available_qty"])
    if available < qty:
        raise InsufficientStockError(
            f"sku {sku_id!r} needs {qty} but only {available} available"
        )

    updated = tx.execute(
        "UPDATE sku_inventory "
        "SET available_qty = available_qty - ?, reserved_qty = reserved_qty + ?, updated_at = ? "
        "WHERE sku_id = ? AND available_qty >= ?",
        (qty, qty, occurred_at, sku_id, qty),
    )
    if updated != 1:
        raise InsufficientStockError(f"sku {sku_id!r} inventory update affected {updated} rows")

    reservation = {
        "reservation_id": f"{order_id}:{sku_id}",
        "order_id": order_id,
        "sku_id": sku_id,
        "qty": qty,
        "status": "reserved",
        "reserved_at": occurred_at,
        "released_at": None,
    }
    tx.execute(
        "INSERT INTO inventory_reservations "
        "(reservation_id, order_id, sku_id, qty, status, reserved_at, released_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            reservation["reservation_id"],
            order_id,
            sku_id,
            qty,
            "reserved",
            occurred_at,
            None,
        ),
    )
    return reservation


def _release_in_tx(
    db: Database,
    tx: Transaction,
    *,
    order_id: str,
    sku_id: str,
    occurred_at: str,
) -> dict[str, Any]:
    """调用方必须已经处于写事务中，并已锁定对应订单行。"""
    row = tx.fetchone(
        "SELECT reservation_id, order_id, sku_id, qty, status, reserved_at, released_at "
        "FROM inventory_reservations WHERE order_id = ? AND sku_id = ?" + _for_update(db),
        (order_id, sku_id),
    )
    if row is None:
        raise ReservationConflictError(
            f"order {order_id!r} has no reservation for sku {sku_id!r}"
        )
    if row["status"] != "reserved":
        raise ReservationConflictError(
            f"reservation {row['reservation_id']!r} is already {row['status']!r}"
        )
    qty = int(row["qty"])
    updated = tx.execute(
        "UPDATE inventory_reservations SET status = 'released', released_at = ? "
        "WHERE reservation_id = ? AND status = 'reserved'",
        (occurred_at, row["reservation_id"]),
    )
    if updated != 1:
        raise ReservationConflictError(
            f"reservation {row['reservation_id']!r} was not in 'reserved' state"
        )
    restored = tx.execute(
        "UPDATE sku_inventory "
        "SET available_qty = available_qty + ?, reserved_qty = reserved_qty - ?, updated_at = ? "
        "WHERE sku_id = ? AND reserved_qty >= ?",
        (qty, qty, occurred_at, sku_id, qty),
    )
    if restored != 1:
        raise InventoryInvariantError(
            f"cannot release {qty} units for sku {sku_id!r}: reserved_qty invariant violated"
        )
    released = dict(row)
    released["status"] = "released"
    released["released_at"] = occurred_at
    return _reservation_to_public(released)


def seed_inventory(
    db: Database,
    sku_id: str,
    available_qty: int,
    updated_at: str | None = None,
) -> dict[str, Any]:
    """幂等初始化 SKU 库存；已存在则原样返回，不覆盖已有预占。"""
    sku_id = require_non_empty_str(sku_id, "sku_id")
    available_qty = require_int(available_qty, "available_qty", min_value=0)
    timestamp = normalize_timestamp(updated_at, "updated_at")
    with db.transaction() as tx:
        tx.execute(
            "INSERT INTO sku_inventory (sku_id, available_qty, reserved_qty, updated_at) "
            "VALUES (?, ?, 0, ?) ON CONFLICT (sku_id) DO NOTHING",
            (sku_id, available_qty, timestamp),
        )
        row = tx.fetchone(
            "SELECT sku_id, available_qty, reserved_qty, updated_at FROM sku_inventory "
            "WHERE sku_id = ?",
            (sku_id,),
        )
    if row is None:  # 防御：插入后必定可读
        raise InventoryInvariantError(f"sku {sku_id!r} row missing after insert")
    return _inventory_to_public(row)


def reserve_inventory(
    db: Database,
    order_id: str,
    sku_id: str,
    qty: int,
    occurred_at: str | None = None,
) -> dict[str, Any]:
    """独立预占入口（与 transition_order 共用同一行锁路径）。"""
    order_id = require_non_empty_str(order_id, "order_id")
    sku_id = require_non_empty_str(sku_id, "sku_id")
    qty = require_int(qty, "qty", min_value=1)
    timestamp = normalize_timestamp(occurred_at, "occurred_at")
    with db.transaction() as tx:
        order = tx.fetchone(
            "SELECT order_id, sku_id, qty FROM orders WHERE order_id = ?" + _for_update(db),
            (order_id,),
        )
        if order is None:
            raise OrderNotFoundError(f"order {order_id!r} does not exist")
        if order["sku_id"] != sku_id or int(order["qty"]) != qty:
            raise ValidationError(
                "reservation must match the order's sku_id and qty"
            )
        reservation = _reserve_in_tx(
            db, tx, order_id=order_id, sku_id=sku_id, qty=qty, occurred_at=timestamp
        )
    return _reservation_to_public(reservation)


def release_inventory(
    db: Database,
    order_id: str,
    sku_id: str,
    occurred_at: str | None = None,
) -> dict[str, Any]:
    """独立释放入口。"""
    order_id = require_non_empty_str(order_id, "order_id")
    sku_id = require_non_empty_str(sku_id, "sku_id")
    timestamp = normalize_timestamp(occurred_at, "occurred_at")
    with db.transaction() as tx:
        order = tx.fetchone(
            "SELECT order_id FROM orders WHERE order_id = ?" + _for_update(db),
            (order_id,),
        )
        if order is None:
            raise OrderNotFoundError(f"order {order_id!r} does not exist")
        reservation = _release_in_tx(
            db, tx, order_id=order_id, sku_id=sku_id, occurred_at=timestamp
        )
    return reservation


def get_inventory(db: Database, sku_id: str) -> dict[str, Any] | None:
    sku_id = require_non_empty_str(sku_id, "sku_id")
    with db.transaction(write=False) as tx:
        row = tx.fetchone(
            "SELECT sku_id, available_qty, reserved_qty, updated_at FROM sku_inventory "
            "WHERE sku_id = ?",
            (sku_id,),
        )
    return _inventory_to_public(row) if row is not None else None


def get_reservation(db: Database, order_id: str, sku_id: str) -> dict[str, Any] | None:
    order_id = require_non_empty_str(order_id, "order_id")
    sku_id = require_non_empty_str(sku_id, "sku_id")
    with db.transaction(write=False) as tx:
        row = tx.fetchone(
            "SELECT reservation_id, order_id, sku_id, qty, status, reserved_at, released_at "
            "FROM inventory_reservations WHERE order_id = ? AND sku_id = ?",
            (order_id, sku_id),
        )
    return _reservation_to_public(row) if row is not None else None
