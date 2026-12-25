"""Acceptance: membership ledger chain completeness and concurrent append safety."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest

from tests.conftest import execute, fetch_all, fetch_one


def _insert_user(dsn: str, user_id: int, email: str) -> None:
    execute(
        dsn,
        "INSERT INTO users (id, email, display_name, membership_seq) VALUES (%s, %s, %s, 0)",
        (user_id, email, f"User {user_id} Synthetic"),
    )


def _ledger_rows(dsn: str, user_id: int):
    return fetch_all(
        dsn,
        "SELECT e.ledger_id, e.membership_seq, e.prev_ledger_id, e.order_id, "
        "       e.entry_type, e.amount_cents, o.ledger_id, o.total_cents, o.user_id "
        "FROM ledger_entries e LEFT JOIN orders o ON o.id = e.order_id "
        "WHERE e.user_id = %s ORDER BY e.membership_seq",
        (user_id,),
    )


def _recursive_chain(dsn: str, user_id: int):
    return fetch_all(
        dsn,
        "WITH RECURSIVE chain AS ("
        "  SELECT ledger_id, membership_seq, prev_ledger_id "
        "  FROM ledger_entries WHERE user_id = %s AND prev_ledger_id IS NULL "
        "  UNION ALL "
        "  SELECT e.ledger_id, e.membership_seq, e.prev_ledger_id "
        "  FROM ledger_entries e JOIN chain c ON e.prev_ledger_id = c.ledger_id "
        ") SELECT ledger_id, membership_seq FROM chain ORDER BY membership_seq",
        (user_id,),
    )


def test_ledger_chain_links_and_sequence_are_complete(seeded_db):
    from solution.app import create_order
    from solution.config import Config

    dsn = seeded_db["dsn"]
    cfg = Config.from_env()
    user_id = 6001
    _insert_user(dsn, user_id, "chain@example.test")

    results = [
        create_order(dsn, user_id, 2001, 1, config=cfg),
        create_order(dsn, user_id, 2001, 2, config=cfg),
        create_order(dsn, user_id, 2002, 1, config=cfg),
    ]

    assert [item["membership_seq"] for item in results] == [1, 2, 3]
    rows = _ledger_rows(dsn, user_id)
    assert [row[1] for row in rows] == [1, 2, 3]
    assert rows[0][2] is None
    assert rows[1][2] == rows[0][0]
    assert rows[2][2] == rows[1][0]
    for index, row in enumerate(rows):
        ledger_id, seq, prev_id, order_id, entry_type, amount, order_ledger, order_total, order_user = row
        assert entry_type == "order_created"
        assert order_ledger == ledger_id
        assert order_total == amount
        assert order_user == user_id
        assert order_id == results[index]["order_id"]
        assert amount == results[index]["total_cents"]
    assert rows[1][2] > 0 and rows[0][0] > 0
    assert len({row[0] for row in rows}) == 3
    assert rows[2][0] > rows[1][0] > rows[0][0]

    roots = fetch_one(
        dsn,
        "SELECT count(*) FROM ledger_entries WHERE user_id = %s AND prev_ledger_id IS NULL",
        (user_id,),
    )
    assert roots[0] == 1
    chain = _recursive_chain(dsn, user_id)
    assert [row[1] for row in chain] == [1, 2, 3]
    assert len(chain) == 3 == len(rows)
    assert fetch_one(dsn, "SELECT membership_seq FROM users WHERE id = %s", (user_id,))[0] == 3


def test_concurrent_same_user_orders_keep_ledger_chain_linear(seeded_db):
    from solution.app import create_order
    from solution.config import Config
    from solution.inventory import InsufficientStock

    dsn = seeded_db["dsn"]
    cfg = Config.from_env()
    user_id = 6002
    _insert_user(dsn, user_id, "concurrent-chain@example.test")
    execute(dsn, "UPDATE inventory SET on_hand = %s WHERE product_id = %s", (30, 2002))

    total = 10
    results: list[dict] = []
    errors: list[str] = []

    def worker(_: int):
        return create_order(dsn, user_id, 2002, 1, config=cfg)

    with ThreadPoolExecutor(max_workers=total) as pool:
        futures = [pool.submit(worker, index) for index in range(total)]
        for future in futures:
            try:
                results.append(future.result())
            except InsufficientStock:
                errors.append("insufficient")
            except Exception as exc:  # pragma: no cover - failure path
                errors.append(repr(exc))

    assert errors == []
    assert len(results) == total
    assert sorted(item["membership_seq"] for item in results) == list(range(1, total + 1))

    rows = _ledger_rows(dsn, user_id)
    assert [row[1] for row in rows] == list(range(1, total + 1))
    assert rows[0][2] is None
    for previous, current in zip(rows, rows[1:]):
        assert current[2] == previous[0]
    assert len({row[0] for row in rows}) == total
    assert len({row[2] for row in rows[1:]}) == total - 1
    assert len({row[3] for row in rows}) == total
    assert all(row[6] == row[0] for row in rows)
    assert fetch_one(dsn, "SELECT membership_seq FROM users WHERE id = %s", (user_id,))[0] == total

    chain = _recursive_chain(dsn, user_id)
    assert [row[1] for row in chain] == list(range(1, total + 1))
    assert fetch_one(dsn, "SELECT on_hand FROM inventory WHERE product_id = %s", (2002,))[0] == 20


def test_append_entry_rejects_corrupted_head_sequence(seeded_db):
    from solution import db, ledger
    from solution.config import Config

    dsn = seeded_db["dsn"]
    cfg = Config.from_env()
    user_id = 6003
    execute(
        dsn,
        "INSERT INTO users (id, email, display_name, membership_seq) VALUES (%s, %s, %s, 2)",
        (user_id, "corrupt-head@example.test", "Corrupt Head Synthetic"),
    )
    execute(
        dsn,
        "INSERT INTO ledger_entries (ledger_id, user_id, order_id, membership_seq, "
        "prev_ledger_id, entry_type, amount_cents) VALUES (4100, %s, NULL, 1, NULL, 'seed', 0)",
        (user_id,),
    )

    with pytest.raises(ledger.LedgerChainError):
        db.run_transaction(
            dsn,
            lambda conn: ledger.append_entry(conn, user_id, None, "probe", 0),
            cfg,
        )
    assert fetch_one(
        dsn, "SELECT count(*) FROM ledger_entries WHERE user_id = %s", (user_id,)
    )[0] == 1
    assert fetch_one(dsn, "SELECT membership_seq FROM users WHERE id = %s", (user_id,))[0] == 2
