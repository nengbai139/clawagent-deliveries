"""Acceptance: order transaction atomicity, rollback and write-interface P95 latency."""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor

import psycopg2
import pytest

from tests.conftest import execute, fetch_all, fetch_one


def _insert_user(dsn: str, user_id: int, email: str) -> None:
    execute(
        dsn,
        "INSERT INTO users (id, email, display_name, membership_seq) VALUES (%s, %s, %s, 0)",
        (user_id, email, f"User {user_id} Synthetic"),
    )


def _counts(dsn: str, user_id: int | None = None):
    if user_id is None:
        orders = fetch_one(dsn, "SELECT count(*) FROM orders")[0]
        ledger = fetch_one(dsn, "SELECT count(*) FROM ledger_entries")[0]
    else:
        orders = fetch_one(dsn, "SELECT count(*) FROM orders WHERE user_id = %s", (user_id,))[0]
        ledger = fetch_one(dsn, "SELECT count(*) FROM ledger_entries WHERE user_id = %s", (user_id,))[0]
    return orders, ledger


def test_create_order_commits_order_inventory_and_ledger_atomically(seeded_db):
    from solution.app import create_order
    from solution.config import Config

    dsn = seeded_db["dsn"]
    cfg = Config.from_env()
    user_id = 7001
    _insert_user(dsn, user_id, "atomic@example.test")
    execute(dsn, "UPDATE inventory SET on_hand = %s WHERE product_id = %s", (5, 2001))

    result = create_order(dsn, user_id, 2001, 2, config=cfg)

    assert result["user_id"] == user_id
    assert result["product_id"] == 2001
    assert result["quantity"] == 2
    assert result["unit_price_cents"] == 19900
    assert result["total_cents"] == 39800
    assert result["remaining_stock"] == 3
    assert result["membership_seq"] == 1
    assert result["prev_ledger_id"] is None

    assert fetch_one(dsn, "SELECT on_hand FROM inventory WHERE product_id = %s", (2001,))[0] == 3
    order = fetch_one(
        dsn,
        "SELECT user_id, product_id, quantity, unit_price_cents, total_cents, status, ledger_id "
        "FROM orders WHERE id = %s",
        (result["order_id"],),
    )
    assert order == (user_id, 2001, 2, 19900, 39800, "created", result["ledger_id"])
    ledger = fetch_one(
        dsn,
        "SELECT user_id, order_id, membership_seq, prev_ledger_id, entry_type, amount_cents "
        "FROM ledger_entries WHERE ledger_id = %s",
        (result["ledger_id"],),
    )
    assert ledger == (user_id, result["order_id"], 1, None, "order_created", 39800)
    assert fetch_one(dsn, "SELECT membership_seq FROM users WHERE id = %s", (user_id,))[0] == 1
    assert _counts(dsn, user_id) == (1, 1)


def test_create_order_rolls_back_all_modules_on_failure(seeded_db):
    from solution.app import create_order
    from solution.config import Config
    from solution.inventory import InsufficientStock

    dsn = seeded_db["dsn"]
    cfg = Config.from_env()
    user_id = 7002
    _insert_user(dsn, user_id, "rollback@example.test")
    execute(dsn, "UPDATE inventory SET on_hand = %s WHERE product_id = %s", (5, 2001))
    baseline = _counts(dsn)

    # 1) Order insertion fails after stock reservation (unknown user => FK violation).
    with pytest.raises(psycopg2.errors.ForeignKeyViolation):
        create_order(dsn, 999999, 2001, 2, config=cfg)
    assert fetch_one(dsn, "SELECT on_hand FROM inventory WHERE product_id = %s", (2001,))[0] == 5
    assert _counts(dsn) == baseline

    # 2) Insufficient stock fails before any order/ledger write, and rolls back cleanly.
    with pytest.raises(InsufficientStock):
        create_order(dsn, user_id, 2001, 99, config=cfg)
    assert fetch_one(dsn, "SELECT on_hand FROM inventory WHERE product_id = %s", (2001,))[0] == 5
    assert _counts(dsn) == baseline
    assert _counts(dsn, user_id) == (0, 0)
    assert fetch_one(dsn, "SELECT membership_seq FROM users WHERE id = %s", (user_id,))[0] == 0

    # 3) Non-positive quantity is rejected before opening a transaction,
    #    even when the product id does not exist (validation happens first).
    with pytest.raises(ValueError):
        create_order(dsn, user_id, 424242, 0, config=cfg)
    with pytest.raises(ValueError):
        create_order(dsn, user_id, 2001, 0, config=cfg)
    with pytest.raises(ValueError):
        create_order(dsn, user_id, 2001, -3, config=cfg)
    assert fetch_one(dsn, "SELECT on_hand FROM inventory WHERE product_id = %s", (2001,))[0] == 5
    assert _counts(dsn) == baseline
    assert _counts(dsn, user_id) == (0, 0)

    # 4) Missing product fails without touching stock.
    with pytest.raises(LookupError):
        create_order(dsn, user_id, 424242, 1, config=cfg)
    assert fetch_one(dsn, "SELECT on_hand FROM inventory WHERE product_id = %s", (2001,))[0] == 5
    assert _counts(dsn) == baseline
    assert _counts(dsn, user_id) == (0, 0)

    # A valid order still succeeds afterwards, proving the schema/session is healthy.
    ok = create_order(dsn, user_id, 2001, 1, config=cfg)
    assert ok["remaining_stock"] == 4
    assert _counts(dsn, user_id) == (1, 1)


def test_write_latency_p95_is_within_config_limit(seeded_db):
    from solution.app import create_order
    from solution.config import Config

    dsn = seeded_db["dsn"]
    cfg = Config.from_env()
    total = cfg.p95_sample_size
    assert total == 50
    assert cfg.p95_rank == 48
    execute(dsn, "UPDATE inventory SET on_hand = %s WHERE product_id = %s", (total, 2002))
    user_ids = list(range(8000, 8000 + total))
    for user_id in user_ids:
        _insert_user(dsn, user_id, f"p95-{user_id}@example.test")

    durations_ms: list[float] = []
    results: list[dict] = []
    errors: list[str] = []

    def worker(user_id: int):
        started = time.perf_counter()
        try:
            result = create_order(dsn, user_id, 2002, 1, config=cfg)
        except Exception as exc:  # pragma: no cover - failure path
            return ("error", repr(exc), None, (time.perf_counter() - started) * 1000)
        elapsed_ms = (time.perf_counter() - started) * 1000
        return ("ok", result, elapsed_ms, elapsed_ms)

    with ThreadPoolExecutor(max_workers=10) as pool:
        for status, payload, duration, _ in pool.map(worker, user_ids):
            if status == "ok":
                results.append(payload)
                durations_ms.append(duration)
            else:
                errors.append(payload)

    assert errors == []
    assert len(results) == total
    assert len(durations_ms) == total
    assert sum(item["quantity"] for item in results) == total
    assert fetch_one(dsn, "SELECT on_hand FROM inventory WHERE product_id = %s", (2002,))[0] == 0
    assert fetch_one(dsn, "SELECT count(*) FROM orders WHERE user_id = ANY(%s)", (user_ids,))[0] == total
    assert fetch_one(
        dsn, "SELECT count(*) FROM ledger_entries WHERE user_id = ANY(%s)", (user_ids,)
    )[0] == total
    assert all(item["membership_seq"] == 1 for item in results)

    ordered = sorted(durations_ms)
    p95_observed = cfg.p95(durations_ms)
    assert p95_observed == ordered[47]  # 48th of 50 ascending (1-based rank 48)
    assert p95_observed == ordered[cfg.p95_rank - 1]
    assert p95_observed <= cfg.p95_max_ms

    error_rate = len(errors) / total
    correctness = len(results) / total
    assert error_rate <= cfg.max_error_rate
    assert correctness >= cfg.min_correctness
    assert error_rate == 0.0 and correctness == 1.0
    assert len(fetch_all(dsn, "SELECT id FROM orders WHERE user_id = ANY(%s)", (user_ids,))) == total
