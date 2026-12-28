from __future__ import annotations

import threading
import time
from datetime import datetime, timezone

import psycopg
import pytest

from app import ledger_svc


def test_unique_constraint_blocks_duplicate_batch(db, insert):
    created = datetime(2026, 8, 2, 9, 0, tzinfo=timezone.utc)
    insert(
        db,
        "ledger_entry",
        [
            {
                "batch_id": "B-UNIQ-01",
                "account_no": "ACCT-1",
                "amount_cents": 100,
                "period": "2026-08",
                "created_at": created,
            }
        ],
    )
    db.commit()
    with pytest.raises(psycopg.errors.UniqueViolation) as exc_info:
        db.execute(
            """
            INSERT INTO ledger_entry (batch_id, account_no, amount_cents, period, created_at)
            VALUES (%s, %s, %s, %s, %s)
            """,
            ("B-UNIQ-01", "ACCT-2", 200, "2026-08", created),
        )
    db.rollback()
    assert exc_info.value.diag.constraint_name == "uq_ledger_entry_batch_id"


def test_record_entry_rejects_existing_batch(db):
    created = datetime(2026, 8, 2, 9, 0, tzinfo=timezone.utc)
    first = ledger_svc.record_entry(
        db,
        batch_id="B-DUP-DIRECT",
        account_no="ACCT-1",
        amount_cents=100,
        period="2026-08",
        created_at=created,
    )
    db.commit()
    second = ledger_svc.record_entry(
        db,
        batch_id="B-DUP-DIRECT",
        account_no="ACCT-2",
        amount_cents=999,
        period="2026-08",
        created_at=created,
    )
    db.commit()
    assert first["status"] == "accepted"
    assert second["status"] == "rejected"
    assert second["reason"] == "duplicate_batch"
    row = db.execute(
        "SELECT account_no, amount_cents FROM ledger_entry WHERE batch_id = %s",
        ("B-DUP-DIRECT",),
    ).fetchone()
    assert row == ("ACCT-1", 100)


def test_two_concurrent_transactions_same_batch_id_one_wins(db, connect):
    created = datetime(2026, 8, 2, 9, 0, tzinfo=timezone.utc)
    barrier = threading.Barrier(2)
    results: dict[str, dict] = {}
    errors: dict[str, str] = {}

    def worker(name: str) -> None:
        conn = connect()
        try:
            barrier.wait(timeout=5)
            result = ledger_svc.record_entry(
                conn,
                batch_id="B-CONC-01",
                account_no=f"ACCT-{name}",
                amount_cents=321,
                period="2026-08",
                created_at=created,
                trace_id=f"trace-{name}",
            )
            if result["status"] == "accepted":
                # 持锁 0.3s 后再提交，保证另一个事务一定撞上唯一约束
                time.sleep(0.3)
                conn.commit()
            else:
                conn.rollback()
            results[name] = result
        except Exception as exc:  # pragma: no cover - 失败时用于定位
            errors[name] = repr(exc)
        finally:
            conn.close()

    threads = [threading.Thread(target=worker, args=(name,)) for name in ("A", "B")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=15)

    assert not errors
    statuses = sorted(result["status"] for result in results.values())
    assert statuses == ["accepted", "rejected"]
    rejected = next(result for result in results.values() if result["status"] == "rejected")
    assert rejected["reason"] == "duplicate_batch"

    check_conn = connect()
    try:
        count = check_conn.execute(
            "SELECT count(*) FROM ledger_entry WHERE batch_id = %s",
            ("B-CONC-01",),
        ).fetchone()[0]
        assert count == 1
    finally:
        check_conn.close()
