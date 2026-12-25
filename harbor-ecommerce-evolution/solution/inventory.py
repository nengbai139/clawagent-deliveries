"""Inventory domain: row-locked stock reservation."""
from __future__ import annotations

from .config import Config
from .db import run_transaction


class InsufficientStock(Exception):
    """Raised when a request exceeds the current on-hand quantity."""

    def __init__(self, product_id: int, requested: int, available: int):
        self.product_id = product_id
        self.requested = requested
        self.available = available
        super().__init__(
            f"insufficient stock for product {product_id}: "
            f"requested {requested}, available {available}"
        )


def reserve_stock(conn, product_id: int, quantity: int) -> int:
    """Reserve ``quantity`` units inside the caller's transaction.

    The inventory row is locked with ``SELECT ... FOR UPDATE`` so concurrent
    reservations serialize and can never oversell.  Returns the remaining
    on-hand quantity.
    """
    if quantity <= 0:
        raise ValueError("quantity must be positive")
    with conn.cursor() as cur:
        cur.execute(
            "SELECT on_hand FROM inventory WHERE product_id = %s FOR UPDATE",
            (product_id,),
        )
        row = cur.fetchone()
        if row is None:
            raise LookupError(f"inventory row missing for product {product_id}")
        on_hand = int(row[0])
        if on_hand < quantity:
            raise InsufficientStock(product_id, quantity, on_hand)
        remaining = on_hand - quantity
        cur.execute(
            "UPDATE inventory SET on_hand = %s, updated_at = now() WHERE product_id = %s",
            (remaining, product_id),
        )
    return remaining


def reserve(dsn: str, product_id: int, quantity: int, config: Config | None = None) -> int:
    """Standalone write entry: reserve stock in its own transaction."""
    cfg = config or Config.from_env()
    return run_transaction(dsn, lambda conn: reserve_stock(conn, product_id, quantity), cfg)
