"""Order write entry: order + inventory + ledger in one transaction."""
from __future__ import annotations

from .config import Config
from .db import run_transaction
from .inventory import reserve_stock
from .ledger import append_entry


def create_order(
    dsn: str,
    user_id: int,
    product_id: int,
    quantity: int,
    *,
    order_id: int | None = None,
    config: Config | None = None,
) -> dict:
    """Create an order and update the inventory and ledger domains atomically.

    Any failure in price lookup, stock reservation, order insertion or ledger
    appending rolls back the whole transaction, so cross-module state can
    never drift.
    """
    cfg = config or Config.from_env()
    if quantity <= 0:
        raise ValueError("quantity must be positive")

    def txn(conn) -> dict:
        with conn.cursor() as cur:
            cur.execute("SELECT price_cents FROM products WHERE id = %s", (product_id,))
            price_row = cur.fetchone()
            if price_row is None:
                raise LookupError(f"product {product_id} not found")
            unit_price_cents = int(price_row[0])
        total_cents = unit_price_cents * quantity
        remaining_stock = reserve_stock(conn, product_id, quantity)
        with conn.cursor() as cur:
            if order_id is None:
                cur.execute(
                    "INSERT INTO orders "
                    "(user_id, product_id, quantity, unit_price_cents, total_cents, status) "
                    "VALUES (%s, %s, %s, %s, %s, 'created') RETURNING id",
                    (user_id, product_id, quantity, unit_price_cents, total_cents),
                )
                new_order_id = int(cur.fetchone()[0])
            else:
                cur.execute(
                    "INSERT INTO orders "
                    "(id, user_id, product_id, quantity, unit_price_cents, total_cents, status) "
                    "VALUES (%s, %s, %s, %s, %s, %s, 'created')",
                    (order_id, user_id, product_id, quantity, unit_price_cents, total_cents),
                )
                new_order_id = int(order_id)
        entry = append_entry(conn, user_id, new_order_id, "order_created", total_cents)
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE orders SET ledger_id = %s WHERE id = %s",
                (entry["ledger_id"], new_order_id),
            )
        return {
            "order_id": new_order_id,
            "user_id": user_id,
            "product_id": product_id,
            "quantity": quantity,
            "unit_price_cents": unit_price_cents,
            "total_cents": total_cents,
            "remaining_stock": remaining_stock,
            **entry,
        }

    return run_transaction(dsn, txn, cfg)
