"""Acceptance: row-locked inventory boundary and 20-way concurrent reservation."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest

from tests.conftest import execute, fetch_one

PRODUCT_ID = 2001


def _stock(dsn: str) -> int:
    return int(fetch_one(dsn, "SELECT on_hand FROM inventory WHERE product_id = %s", (PRODUCT_ID,))[0])


def test_decrement_to_zero_succeeds_then_next_fails(seeded_db):
    from solution import inventory
    from solution.config import Config

    dsn = seeded_db["dsn"]
    execute(dsn, "UPDATE inventory SET on_hand = %s WHERE product_id = %s", (1, PRODUCT_ID))
    cfg = Config.from_env()

    remaining = inventory.reserve(dsn, PRODUCT_ID, 1, config=cfg)
    assert remaining == 0
    assert _stock(dsn) == 0

    with pytest.raises(inventory.InsufficientStock) as excinfo:
        inventory.reserve(dsn, PRODUCT_ID, 1, config=cfg)
    assert excinfo.value.product_id == PRODUCT_ID
    assert excinfo.value.available == 0
    assert _stock(dsn) == 0

    # Quantity larger than remaining must also fail; stock stays at zero.
    with pytest.raises(inventory.InsufficientStock):
        inventory.reserve(dsn, PRODUCT_ID, 2, config=cfg)
    assert _stock(dsn) == 0


def test_reserve_rejects_non_positive_quantity(seeded_db):
    from solution import inventory
    from solution.config import Config

    dsn = seeded_db["dsn"]
    cfg = Config.from_env()
    before = _stock(dsn)
    assert before == 10

    for bad in (0, -1, -5):
        with pytest.raises(ValueError):
            inventory.reserve(dsn, PRODUCT_ID, bad, config=cfg)
    assert _stock(dsn) == before


def test_concurrent_decrements_never_oversell(seeded_db):
    from solution import inventory
    from solution.config import Config

    dsn = seeded_db["dsn"]
    cfg = Config.from_env()
    execute(dsn, "UPDATE inventory SET on_hand = %s WHERE product_id = %s", (10, PRODUCT_ID))

    total = 20
    successes: list[int] = []
    insufficient = 0
    unexpected: list[str] = []

    def worker(_: int):
        return inventory.reserve(dsn, PRODUCT_ID, 1, config=cfg)

    with ThreadPoolExecutor(max_workers=total) as pool:
        futures = [pool.submit(worker, index) for index in range(total)]
        for future in futures:
            try:
                successes.append(future.result())
            except inventory.InsufficientStock:
                insufficient += 1
            except Exception as exc:  # pragma: no cover - failure path
                unexpected.append(repr(exc))

    assert unexpected == []
    assert len(successes) == 10
    assert insufficient == 10
    assert sorted(successes) == list(range(0, 10))  # each winning call saw 10..1 left
    assert _stock(dsn) == 0

    error_rate = len(unexpected) / total
    correctness = (len(successes) + insufficient) / total
    assert error_rate <= cfg.max_error_rate
    assert correctness >= cfg.min_correctness
    assert error_rate == 0.0
    assert correctness == 1.0
