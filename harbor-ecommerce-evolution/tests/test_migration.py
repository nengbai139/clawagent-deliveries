"""Acceptance: migrations apply up/down on an empty schema and seed is repeatable."""
from __future__ import annotations

from tests.conftest import execute, fetch_all, fetch_one, require_solution_package

EXPECTED_TABLES = {"users", "products", "inventory", "orders", "ledger_entries"}


def _tables(dsn: str) -> set[str]:
    rows = fetch_all(
        dsn,
        "SELECT table_name FROM information_schema.tables "
        "WHERE table_schema = current_schema() AND table_type = 'BASE TABLE'",
    )
    return {row[0] for row in rows}


def _columns(dsn: str, table: str) -> set[str]:
    rows = fetch_all(
        dsn,
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = current_schema() AND table_name = %s",
        (table,),
    )
    return {row[0] for row in rows}


def _foreign_keys(dsn: str, table: str) -> set[str]:
    rows = fetch_all(
        dsn,
        "SELECT kcu.column_name FROM information_schema.table_constraints tc "
        "JOIN information_schema.key_column_usage kcu "
        "  ON tc.constraint_name = kcu.constraint_name "
        " AND tc.table_schema = kcu.table_schema "
        "WHERE tc.table_schema = current_schema() "
        "  AND tc.table_name = %s AND tc.constraint_type = 'FOREIGN KEY'",
        (table,),
    )
    return {row[0] for row in rows}


def test_migration_up_creates_all_tables_and_down_drops_them(empty_db):
    require_solution_package()
    from tools import migrate

    dsn = empty_db["dsn"]
    assert _tables(dsn) == set(), "fresh schema must start empty"

    applied = migrate.migrate_up(dsn)
    assert applied == ["001_init.sql", "002_add_ledger.sql"]
    assert _tables(dsn) == EXPECTED_TABLES
    assert {"membership_seq"} <= _columns(dsn, "users")
    assert {"ledger_id"} <= _columns(dsn, "orders")
    assert {"ledger_id", "user_id", "order_id", "membership_seq", "prev_ledger_id"} <= _columns(
        dsn, "ledger_entries"
    )
    assert "ledger_id" in _foreign_keys(dsn, "orders")
    assert {"prev_ledger_id", "order_id", "user_id"} <= _foreign_keys(dsn, "ledger_entries")

    # Fresh schema + up must produce a ledger table with no rows (empty state).
    assert fetch_one(dsn, "SELECT count(*) FROM ledger_entries")[0] == 0

    reverted = migrate.migrate_down(dsn)
    assert reverted == ["002_add_ledger.sql", "001_init.sql"]
    assert _tables(dsn) == set(), "down must remove every table created by up"


def test_seed_is_repeatable_and_deterministic(migrated_db):
    require_solution_package()
    from seed import seed_database

    dsn = migrated_db["dsn"]

    def snapshot():
        return {
            "users": fetch_all(
                dsn, "SELECT id, email, display_name, membership_seq FROM users ORDER BY id"
            ),
            "products": fetch_all(dsn, "SELECT id, sku, name, price_cents FROM products ORDER BY id"),
            "inventory": fetch_all(dsn, "SELECT product_id, on_hand FROM inventory ORDER BY product_id"),
            "ledger": fetch_all(
                dsn,
                "SELECT ledger_id, user_id, order_id, membership_seq, prev_ledger_id, "
                "entry_type, amount_cents FROM ledger_entries ORDER BY ledger_id",
            ),
            "orders": fetch_all(
                dsn,
                "SELECT id, user_id, product_id, quantity, unit_price_cents, total_cents, "
                "status, ledger_id FROM orders ORDER BY id",
            ),
        }

    first = seed_database(dsn)
    snap1 = snapshot()
    second = seed_database(dsn)
    snap2 = snapshot()

    assert first == second == {
        "users": 2,
        "products": 3,
        "inventory": 3,
        "ledger_entries": 2,
        "orders": 2,
    }
    assert snap1 == snap2
    assert len(snap1["users"]) == 2
    assert len(snap1["products"]) == 3
    assert len(snap1["inventory"]) == 3
    assert len(snap1["orders"]) == 2
    assert len(snap1["ledger"]) == 2
    # Seeded ledger roots start a valid chain with prev_ledger_id = NULL.
    assert all(row[4] is None and row[3] == 1 for row in snap1["ledger"])
    # Next generated ids stay deterministic after seed (setval 5000 -> 5001).
    conn_dsn = dsn
    execute(conn_dsn, "SELECT 1")
    seq = fetch_one(
        conn_dsn,
        "SELECT last_value FROM pg_sequences WHERE schemaname = current_schema() "
        "AND sequencename LIKE 'orders%'",
    )
    assert seq is not None and int(seq[0]) == 5000
