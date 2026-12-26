"""参考解自测：清分 -> 结算 -> 对账全链路（在全新迁移库上运行）。"""

from __future__ import annotations

import os
import sys
import threading
from pathlib import Path

import psycopg2
import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import clearing_service  # noqa: E402
import recon_service  # noqa: E402
import settlement_service  # noqa: E402
import txn_lock  # noqa: E402

DEFAULT_DSN = "postgresql://clearing:clearing@127.0.0.1:55433/clearing"


def _dsn() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_DSN)


@pytest.fixture()
def db():
    os.environ["DATABASE_URL"] = _dsn()
    conn = psycopg2.connect(_dsn())
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute(
                "TRUNCATE TABLE reconciliation_alerts, settlement_records, "
                "clearing_records, orders, accounts RESTART IDENTITY CASCADE"
            )
            cur.execute(
                "INSERT INTO accounts (account_id, owner_name) VALUES "
                "('ACC-T1', '虚构商户T1'), ('ACC-T2', '虚构商户T2')"
            )
            cur.execute(
                "INSERT INTO orders (order_id, account_id, amount_cents) VALUES "
                "('ORD-T1', 'ACC-T1', 1500), ('ORD-T2', 'ACC-T1', 2500), "
                "('ORD-T3', 'ACC-T2', 800)"
            )
        yield conn
    finally:
        conn.close()


def _scalar(db, sql, params=()):
    with db.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone()[0]


def test_clear_settle_and_reconcile_end_to_end(db):
    summary = clearing_service.clear_pending_orders()
    assert summary["orders_cleared"] == 3
    assert summary["total_cents"] == 4800
    assert summary["accounts"] == {
        "ACC-T1": {"orders": 2, "amount_cents": 4000},
        "ACC-T2": {"orders": 1, "amount_cents": 800},
    }

    with db.cursor() as cur:
        cur.execute("SELECT clearing_id, order_id FROM clearing_records ORDER BY order_id")
        ids = dict((order_id, clearing_id) for clearing_id, order_id in cur.fetchall())

    settlement_service.settle_clearing(ids["ORD-T1"], "self-1")
    settlement_service.settle_clearing(ids["ORD-T2"], "self-2")
    settlement_service.settle_clearing(ids["ORD-T3"], "self-3")

    assert _scalar(db, "SELECT balance_cents FROM accounts WHERE account_id = 'ACC-T1'") == 4000
    assert _scalar(db, "SELECT balance_cents FROM accounts WHERE account_id = 'ACC-T2'") == 800
    assert recon_service.reconcile() == []


def test_duplicate_settlement_is_rejected(db):
    clearing_service.clear_pending_orders()
    clearing_id = _scalar(
        db, "SELECT clearing_id FROM clearing_records WHERE order_id = 'ORD-T1'"
    )
    settlement_service.settle_clearing(clearing_id, "dup-key")
    with pytest.raises(txn_lock.DuplicateSettlementError):
        settlement_service.settle_clearing(clearing_id, "dup-key")
    assert _scalar(db, "SELECT count(*) FROM settlement_records") == 1
    assert _scalar(db, "SELECT balance_cents FROM accounts WHERE account_id = 'ACC-T1'") == 1500


def test_concurrent_settlement_only_one_succeeds(db):
    clearing_service.clear_pending_orders()
    clearing_id = _scalar(
        db, "SELECT clearing_id FROM clearing_records WHERE order_id = 'ORD-T2'"
    )
    workers = 6
    barrier = threading.Barrier(workers)
    outcomes: list[str] = []
    lock = threading.Lock()

    def worker(i: int) -> None:
        barrier.wait(timeout=10)
        try:
            settlement_service.settle_clearing(clearing_id, f"concurrent-{i}")
            kind = "ok"
        except txn_lock.DuplicateSettlementError:
            kind = "duplicate"
        with lock:
            outcomes.append(kind)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(workers)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert outcomes.count("ok") == 1
    assert outcomes.count("duplicate") == workers - 1
    assert _scalar(db, "SELECT balance_cents FROM accounts WHERE account_id = 'ACC-T1'") == 2500


def test_reconcile_detects_missing_settlement(db):
    clearing_service.clear_pending_orders()
    with db.cursor() as cur:
        cur.execute(
            "UPDATE clearing_records SET status = 'settled' WHERE order_id = 'ORD-T1'"
        )
    alerts = recon_service.reconcile(account_id="ACC-T1")
    assert len(alerts) == 1
    assert alerts[0]["kind"] == "missing_settlement"
    assert alerts[0]["expected_cents"] == 1500
