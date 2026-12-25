"""Deterministic, repeatable seed data (entirely synthetic).

Running this script truncates the five business tables and re-inserts the
same rows every time, so the seed state is byte-for-byte reproducible.
"""
from __future__ import annotations

import argparse
import json
from typing import Iterable

from tools.migrate import connect, default_dsn

SEED_USERS = [
    (1001, "alice@example.test", "Alice Synthetic"),
    (1002, "bob@example.test", "Bob Synthetic"),
]
SEED_PRODUCTS = [
    (2001, "SKU-001", "Mechanical Keyboard", 19900),
    (2002, "SKU-002", "USB-C Hub", 8900),
    (2003, "SKU-003", "Laptop Stand", 12900),
]
SEED_INVENTORY = [
    (2001, 10),
    (2002, 5),
    (2003, 0),
]
# (ledger_id, user_id, order_id, membership_seq, prev_ledger_id, entry_type, amount_cents)
SEED_LEDGER = [
    (4001, 1001, 3001, 1, None, "seed_open", 19900),
    (4002, 1002, 3002, 1, None, "seed_open", 17800),
]
# (order_id, user_id, product_id, quantity, unit_price_cents, total_cents, ledger_id)
SEED_ORDERS = [
    (3001, 1001, 2001, 1, 19900, 19900, 4001),
    (3002, 1002, 2002, 2, 8900, 17800, 4002),
]


def seed_database(dsn: str | None = None) -> dict:
    conn = connect(dsn or default_dsn())
    try:
        with conn.cursor() as cur:
            cur.execute(
                "TRUNCATE TABLE orders, ledger_entries, inventory, products, users "
                "RESTART IDENTITY CASCADE"
            )
            cur.executemany(
                "INSERT INTO users (id, email, display_name, membership_seq) VALUES (%s, %s, %s, %s)",
                [(uid, email, name, 1) for uid, email, name in SEED_USERS],
            )
            cur.executemany(
                "INSERT INTO products (id, sku, name, price_cents) VALUES (%s, %s, %s, %s)",
                SEED_PRODUCTS,
            )
            cur.executemany(
                "INSERT INTO inventory (product_id, on_hand) VALUES (%s, %s)",
                SEED_INVENTORY,
            )
            # orders.ledger_id and ledger_entries.order_id reference each other,
            # so insert orders without a ledger link, add ledger rows, then link.
            cur.executemany(
                "INSERT INTO orders "
                "(id, user_id, product_id, quantity, unit_price_cents, total_cents, status) "
                "VALUES (%s, %s, %s, %s, %s, %s, 'created')",
                [(order_id, uid, pid, qty, unit, total) for order_id, uid, pid, qty, unit, total, _ in SEED_ORDERS],
            )
            cur.executemany(
                "INSERT INTO ledger_entries "
                "(ledger_id, user_id, order_id, membership_seq, prev_ledger_id, entry_type, amount_cents) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                SEED_LEDGER,
            )
            cur.executemany(
                "UPDATE orders SET ledger_id = %s WHERE id = %s",
                [(ledger_id, order_id) for order_id, _, _, _, _, _, ledger_id in SEED_ORDERS],
            )
            cur.execute("SELECT setval(pg_get_serial_sequence('ledger_entries', 'ledger_id'), %s, true)", (5000,))
            cur.execute("SELECT setval(pg_get_serial_sequence('orders', 'id'), %s, true)", (5000,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return {
        "users": len(SEED_USERS),
        "products": len(SEED_PRODUCTS),
        "inventory": len(SEED_INVENTORY),
        "ledger_entries": len(SEED_LEDGER),
        "orders": len(SEED_ORDERS),
    }


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Reset and load synthetic seed data")
    parser.add_argument("--dsn", default=None, help="PostgreSQL DSN (defaults to $ECOM_DATABASE_URL)")
    args = parser.parse_args(list(argv) if argv is not None else None)
    print(json.dumps(seed_database(args.dsn), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
