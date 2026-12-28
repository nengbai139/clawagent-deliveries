"""并发判分测试（10 项）：丢失更新、透支、转账死锁、幂等写入、错误率与版本号。"""

from __future__ import annotations

from datetime import date

import psycopg2
import pytest

import config
from helpers import run_in_threads, seed_accounts, utc


def _get_balance(dsn: str, account_id: str):
    import src.balance_service as balance_service

    conn = psycopg2.connect(dsn)
    try:
        return balance_service.get_balance(conn, account_id)
    finally:
        conn.close()


def test_concurrency_deposits_no_lost_updates(migrated_db):
    import src.balance_service as balance_service

    dsn = migrated_db["dsn"]
    workers = config.concurrency()
    seed_accounts(dsn, {"ACC-DEP": 0})

    def worker(conn, _index):
        for _ in range(5):
            balance_service.update_balance(conn, "ACC-DEP", 100)
        return "ok"

    _, errors, _ = run_in_threads(dsn, workers, worker)
    assert errors == []
    snapshot = _get_balance(dsn, "ACC-DEP")
    assert snapshot.balance_cents == workers * 5 * 100
    assert snapshot.version == workers * 5


def test_concurrency_withdrawals_exact_total(migrated_db):
    import src.balance_service as balance_service

    dsn = migrated_db["dsn"]
    workers = config.concurrency()
    seed_accounts(dsn, {"ACC-WD": workers * 5 * 100})

    def worker(conn, _index):
        for _ in range(5):
            balance_service.update_balance(conn, "ACC-WD", -100)
        return "ok"

    _, errors, _ = run_in_threads(dsn, workers, worker)
    assert errors == []
    snapshot = _get_balance(dsn, "ACC-WD")
    assert snapshot.balance_cents == 0
    assert snapshot.version == workers * 5


def test_concurrency_withdraw_never_overdraws(migrated_db):
    import src.balance_service as balance_service

    dsn = migrated_db["dsn"]
    workers = config.concurrency()
    seed_accounts(dsn, {"ACC-OD": 500})

    def worker(conn, _index):
        try:
            balance_service.update_balance(conn, "ACC-OD", -100)
            return "ok"
        except balance_service.InsufficientFundsError:
            return "insufficient"

    results, errors, _ = run_in_threads(dsn, workers, worker)
    assert errors == []
    assert results.count("ok") == 5
    assert results.count("insufficient") == workers - 5
    snapshot = _get_balance(dsn, "ACC-OD")
    assert snapshot.balance_cents == 0
    assert snapshot.version == 5


def test_concurrency_transfer_conserves_total(migrated_db):
    import src.balance_service as balance_service

    dsn = migrated_db["dsn"]
    workers = config.concurrency()
    seed_accounts(dsn, {"ACC-FROM": 10_000_000, "ACC-TO": 0})

    def worker(conn, _index):
        for _ in range(5):
            balance_service.transfer(conn, "ACC-FROM", "ACC-TO", 1_000)
        return "ok"

    _, errors, _ = run_in_threads(dsn, workers, worker)
    assert errors == []
    total_transferred = workers * 5 * 1_000
    source = _get_balance(dsn, "ACC-FROM")
    target = _get_balance(dsn, "ACC-TO")
    assert source.balance_cents == 10_000_000 - total_transferred
    assert target.balance_cents == total_transferred
    assert source.balance_cents + target.balance_cents == 10_000_000
    assert source.version == workers * 5
    assert target.version == workers * 5


def test_concurrency_bidirectional_transfers_deadlock_free(migrated_db):
    import src.balance_service as balance_service

    dsn = migrated_db["dsn"]
    workers = config.concurrency()
    seed_accounts(dsn, {"ACC-LEFT": 5_000_000, "ACC-RIGHT": 5_000_000})

    def worker(conn, index):
        for _ in range(5):
            if index % 2 == 0:
                balance_service.transfer(conn, "ACC-LEFT", "ACC-RIGHT", 100)
            else:
                balance_service.transfer(conn, "ACC-RIGHT", "ACC-LEFT", 100)
        return "ok"

    _, errors, elapsed = run_in_threads(dsn, workers, worker)
    assert errors == []
    assert elapsed <= config.max_lock_wait_ms() / 1000.0
    even = sum(1 for i in range(workers) if i % 2 == 0)
    odd = workers - even
    expected_left = 5_000_000 - even * 5 * 100 + odd * 5 * 100
    left = _get_balance(dsn, "ACC-LEFT")
    right = _get_balance(dsn, "ACC-RIGHT")
    assert left.balance_cents == expected_left
    assert right.balance_cents == 10_000_000 - expected_left
    assert left.version == workers * 5
    assert right.version == workers * 5


def test_concurrency_idempotent_batch_posting_single_row(migrated_db):
    import src.ledger_service as ledger_service

    dsn = migrated_db["dsn"]
    seed_accounts(dsn, {"ACC-IDEM": 0})
    key = "IDEM-CONCURRENT-1"

    def worker(conn, _index):
        return ledger_service.record_ledger(
            conn,
            batch_id="BATCH-IDEM",
            account_id="ACC-IDEM",
            amount_cents=1_000,
            fee_cents=100,
            direction="credit",
            status="posted",
            posted_at=utc(2026, 2, 1),
            idempotency_key=key,
        )

    results, errors, _ = run_in_threads(dsn, workers=config.concurrency(), fn=worker)
    assert errors == []
    assert len({entry.ledger_id for entry in results}) == 1
    assert all(entry.net_cents == 900 for entry in results)

    conn = psycopg2.connect(dsn)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) FROM ledger_entries WHERE idempotency_key = %s",
                (key,),
            )
            assert cur.fetchone()[0] == 1
        zero_fee = ledger_service.record_ledger(
            conn,
            batch_id="BATCH-ZERO",
            account_id="ACC-IDEM",
            amount_cents=500,
            fee_cents=500,
            direction="credit",
            status="posted",
            posted_at=utc(2026, 2, 1),
            idempotency_key="IDEM-ZERO-NET",
        )
        assert zero_fee.net_cents == 0
        with pytest.raises(ValueError):
            ledger_service.record_ledger(
                conn,
                batch_id="BATCH-BAD",
                account_id="ACC-IDEM",
                amount_cents=500,
                fee_cents=10,
                direction="sideways",
                status="posted",
                posted_at=utc(2026, 2, 1),
                idempotency_key="IDEM-BAD-DIRECTION",
            )
    finally:
        conn.close()


def test_concurrency_version_and_balance_exact(migrated_db):
    import src.balance_service as balance_service

    dsn = migrated_db["dsn"]
    workers = config.concurrency()
    seed_accounts(dsn, {"ACC-VER": 0})

    def worker(conn, _index):
        for _ in range(5):
            balance_service.update_balance(conn, "ACC-VER", 50)
        return "ok"

    _, errors, elapsed = run_in_threads(dsn, workers, worker)
    assert errors == []
    assert elapsed <= config.max_lock_wait_ms() / 1000.0
    snapshot = _get_balance(dsn, "ACC-VER")
    assert snapshot.balance_cents == workers * 5 * 50
    assert snapshot.version == workers * 5


def test_concurrency_mixed_workload_error_rate_below_threshold(migrated_db):
    import src.balance_service as balance_service
    from src.cache import BalanceCache

    dsn = migrated_db["dsn"]
    workers = config.concurrency()
    seed_accounts(dsn, {"ACC-MIX": 1_000})
    cache = BalanceCache()

    def worker(conn, _index):
        for iteration in range(10):
            if iteration % 2 == 0:
                balance_service.update_balance(conn, "ACC-MIX", 10, cache=cache)
            else:
                balance_service.get_balance_cached(conn, "ACC-MIX", cache=cache)
        return "ok"

    _, errors, _ = run_in_threads(dsn, workers, worker)
    total_operations = workers * 10
    error_rate = len(errors) / total_operations
    assert error_rate <= config.max_error_rate(), errors[:3]
    expected = 1_000 + workers * 5 * 10

    conn = psycopg2.connect(dsn)
    try:
        cached = balance_service.get_balance_cached(conn, "ACC-MIX", cache=cache)
        direct = balance_service.get_balance(conn, "ACC-MIX")
    finally:
        conn.close()
    assert cached == expected
    assert direct.balance_cents == expected
    assert direct.version == workers * 5


def test_concurrency_deposit_withdraw_matches_net_sum(migrated_db):
    import src.balance_service as balance_service

    dsn = migrated_db["dsn"]
    workers = config.concurrency()
    seed_accounts(dsn, {"ACC-NET": 0})

    def worker(conn, _index):
        for _ in range(3):
            balance_service.update_balance(conn, "ACC-NET", 300)
            balance_service.update_balance(conn, "ACC-NET", -100)
        return "ok"

    _, errors, _ = run_in_threads(dsn, workers, worker)
    assert errors == []
    net_sum = workers * 3 * (300 - 100)
    snapshot = _get_balance(dsn, "ACC-NET")
    assert snapshot.balance_cents == net_sum
    assert snapshot.version == workers * 6


def test_concurrency_sequential_read_after_writes_is_consistent(migrated_db):
    import src.balance_service as balance_service
    from src.cache import BalanceCache

    dsn = migrated_db["dsn"]
    workers = config.concurrency()
    seed_accounts(dsn, {"ACC-SEQ": 0})

    def worker(conn, _index):
        for _ in range(5):
            balance_service.update_balance(conn, "ACC-SEQ", 100)
        return "ok"

    _, errors, _ = run_in_threads(dsn, workers, worker)
    assert errors == []
    expected = workers * 5 * 100

    conn = psycopg2.connect(dsn)
    try:
        fresh_cache = BalanceCache()
        assert balance_service.get_balance_cached(conn, "ACC-SEQ", cache=fresh_cache) == expected
        assert balance_service.get_balance(conn, "ACC-SEQ").balance_cents == expected
        with conn.cursor() as cur:
            cur.execute(
                "SELECT balance_cents, version FROM account_balances WHERE account_id = %s",
                ("ACC-SEQ",),
            )
            row = cur.fetchone()
            assert int(row[0]) == expected
            assert int(row[1]) == workers * 5
    finally:
        conn.close()