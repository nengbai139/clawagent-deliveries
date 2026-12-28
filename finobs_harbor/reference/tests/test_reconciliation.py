from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest
from prometheus_client import CollectorRegistry

from app import ledger_svc, observe


def _metrics() -> observe.ReconcileMetrics:
    return observe.ReconcileMetrics(registry=CollectorRegistry())


def test_validate_period_accepts_valid_and_rejects_invalid():
    assert ledger_svc.validate_period("2026-01") == "2026-01"
    assert ledger_svc.validate_period("2026-07") == "2026-07"
    assert ledger_svc.validate_period("2026-12") == "2026-12"
    for bad in ("2026-00", "2026-13", "2026-1", "2026-007", "2026/07", "26-07", "", "2026-07 "):
        with pytest.raises(ValueError, match="invalid period"):
            ledger_svc.validate_period(bad)


def test_expected_period_uses_utc_month():
    utc_plus_8 = timezone(timedelta(hours=8))
    # 2026-08-01 02:00+08:00 == 2026-07-31 18:00 UTC ⇒ 账期应为 2026-07
    assert ledger_svc.expected_period(datetime(2026, 8, 1, 2, 0, tzinfo=utc_plus_8)) == "2026-07"
    assert ledger_svc.expected_period(datetime(2026, 12, 1, 0, 0)) == "2026-12"
    assert ledger_svc.expected_period(date(2026, 3, 31)) == "2026-03"
    assert ledger_svc.expected_period("2026-08-01T09:00:00Z") == "2026-08"
    assert ledger_svc.expected_period("2026-06-15T09:00:00+08:00") == "2026-06"
    now_period = ledger_svc.expected_period(None)
    assert now_period == datetime.now(timezone.utc).strftime("%Y-%m")
    with pytest.raises(TypeError, match="unsupported created_at type"):
        ledger_svc.expected_period(12345)  # type: ignore[arg-type]


def test_is_cross_period_detects_mismatch():
    created = datetime(2026, 8, 3, 10, 0, tzinfo=timezone.utc)
    assert ledger_svc.is_cross_period("2026-07", created) is True
    assert ledger_svc.is_cross_period("2026-08", created) is False


def test_aggregate_by_batch_sums_amounts():
    rows = [
        {"batch_id": "A", "amount_cents": 100},
        {"batch_id": "B", "amount_cents": 50},
        {"batch_id": "A", "amount_cents": 25},
    ]
    assert ledger_svc.aggregate_by_batch(rows) == {"A": 125, "B": 50}
    assert ledger_svc.aggregate_by_batch([]) == {}


def test_reconcile_seeded_data_rejects_cross_period_and_duplicates(seeded_db):
    conn, raw_rows, history_rows = seeded_db
    result = ledger_svc.reconcile(conn, trace_id="trace-seed", metrics=_metrics())
    conn.commit()

    expected_accepted = sorted(
        {
            row["batch_id"]
            for row in raw_rows
            if row["batch_id"].startswith(("B-202607-", "B-202608-0"))
        }
    )
    assert result["accepted_batches"] == expected_accepted
    assert result["accepted_count"] == 4
    assert result["rejected_count"] == 5
    assert result["total_batches"] == 9
    assert result["error_rate"] == pytest.approx(5 / 9)
    assert result["trace_id"] == "trace-seed"
    expected_amount = sum(
        row["amount_cents"] for row in raw_rows if row["batch_id"] in expected_accepted
    )
    assert result["accepted_amount_cents"] == expected_amount

    reasons = {row["batch_id"]: row["reason"] for row in result["rejected_batches"]}
    assert reasons == {
        "B-202608-D01": "duplicate_batch",
        "B-202608-D02": "duplicate_batch",
        "B-202608-X01": "cross_period",
        "B-202608-X02": "cross_period",
        "B-202609-X03": "cross_period",
    }

    stored = conn.execute("SELECT batch_id FROM ledger_entry ORDER BY batch_id").fetchall()
    stored_batches = [row[0] for row in stored]
    assert len(stored_batches) == len(history_rows) + 4
    for batch_id in expected_accepted:
        assert batch_id in stored_batches
    for rejected in reasons:
        assert rejected not in stored_batches


def test_reconcile_empty_raw_returns_zeroes(db):
    result = ledger_svc.reconcile(db, metrics=_metrics())
    db.commit()
    assert result["total_batches"] == 0
    assert result["accepted_batches"] == []
    assert result["rejected_batches"] == []
    assert result["accepted_amount_cents"] == 0
    assert result["error_rate"] == 0.0
    assert result["p95_ms"] >= 0.0
    assert len(result["trace_id"]) == 32


def test_reconcile_rejects_existing_batch_as_duplicate(db, insert):
    created = datetime(2026, 8, 1, 9, 0, tzinfo=timezone.utc)
    insert(
        db,
        "ledger_entry",
        [
            {
                "batch_id": "B-EXIST-01",
                "account_no": "ACCT-1",
                "amount_cents": 500,
                "period": "2026-08",
                "created_at": created,
            }
        ],
    )
    insert(
        db,
        "ledger_raw",
        [
            {
                "batch_id": "B-EXIST-01",
                "account_no": "ACCT-1",
                "amount_cents": 500,
                "period": "2026-08",
                "created_at": created,
            }
        ],
    )
    db.commit()
    result = ledger_svc.reconcile(db, metrics=_metrics())
    db.commit()
    assert result["accepted_batches"] == []
    assert result["rejected_batches"] == [
        {"batch_id": "B-EXIST-01", "reason": "duplicate_batch"}
    ]
    count = db.execute("SELECT count(*) FROM ledger_entry").fetchone()[0]
    assert count == 1


def test_reconcile_second_run_rejects_everything(seeded_db):
    conn, _raw_rows, _history_rows = seeded_db
    first = ledger_svc.reconcile(conn, metrics=_metrics())
    conn.commit()
    second = ledger_svc.reconcile(conn, metrics=_metrics())
    conn.commit()
    assert first["accepted_count"] == 4
    assert second["accepted_batches"] == []
    assert second["rejected_count"] == 9
    reasons = {row["batch_id"]: row["reason"] for row in second["rejected_batches"]}
    assert reasons["B-202607-001"] == "duplicate_batch"
    assert reasons["B-202608-D01"] == "duplicate_batch"
    assert reasons["B-202608-X01"] == "cross_period"
    count = conn.execute("SELECT count(*) FROM ledger_entry").fetchone()[0]
    assert count == 6


def test_record_entry_rejects_cross_period(db):
    result = ledger_svc.record_entry(
        db,
        batch_id="B-CROSS-01",
        account_no="ACCT-9",
        amount_cents=100,
        period="2026-07",
        created_at=datetime(2026, 8, 2, 9, 0, tzinfo=timezone.utc),
        trace_id="trace-cross-direct",
    )
    db.commit()
    assert result["status"] == "rejected"
    assert result["reason"] == "cross_period"
    assert result["batch_id"] == "B-CROSS-01"
    assert result["trace_id"] == "trace-cross-direct"
    assert isinstance(result["duration_ms"], float) and result["duration_ms"] >= 0.0
    assert set(result) == {"status", "batch_id", "reason", "trace_id", "duration_ms"}
    assert db.execute("SELECT count(*) FROM ledger_entry").fetchone()[0] == 0


def test_record_entry_rejects_invalid_period(db):
    for idx, bad_period in enumerate(("2026-13", "2026-1", "2026/08")):
        result = ledger_svc.record_entry(
            db,
            batch_id=f"B-BAD-PERIOD-{idx}",
            account_no="ACCT-9",
            amount_cents=100,
            period=bad_period,
            created_at=datetime(2026, 8, 2, 9, 0, tzinfo=timezone.utc),
            trace_id="trace-bad-period",
        )
        assert result["status"] == "rejected"
        assert result["reason"] == "invalid_period"
        assert result["batch_id"] == f"B-BAD-PERIOD-{idx}"
        assert result["trace_id"] == "trace-bad-period"
        assert set(result) == {"status", "batch_id", "reason", "trace_id", "duration_ms"}
    db.commit()
    assert db.execute("SELECT count(*) FROM ledger_entry").fetchone()[0] == 0


def test_record_entry_rejects_empty_batch_id(db):
    result = ledger_svc.record_entry(
        db,
        batch_id="   ",
        account_no="ACCT-9",
        amount_cents=100,
        period="2026-08",
        created_at=datetime(2026, 8, 2, 9, 0, tzinfo=timezone.utc),
        trace_id="trace-empty-batch",
    )
    assert result["status"] == "rejected"
    assert result["reason"] == "invalid_batch"
    assert result["batch_id"] == "   "
    assert result["trace_id"] == "trace-empty-batch"
    assert set(result) == {"status", "batch_id", "reason", "trace_id", "duration_ms"}


def test_record_entry_accepts_valid_and_persists(db):
    created = datetime(2026, 8, 2, 9, 0, tzinfo=timezone.utc)
    result = ledger_svc.record_entry(
        db,
        batch_id="B-OK-01",
        account_no="ACCT-7",
        amount_cents=12345,
        period="2026-08",
        created_at=created,
        trace_id="trace-ok",
    )
    db.commit()
    assert result["status"] == "accepted"
    assert isinstance(result["entry_id"], int)
    assert result["amount_cents"] == 12345
    assert result["trace_id"] == "trace-ok"
    row = db.execute(
        "SELECT batch_id, account_no, amount_cents, period FROM ledger_entry WHERE entry_id = %s",
        (result["entry_id"],),
    ).fetchone()
    assert row == ("B-OK-01", "ACCT-7", 12345, "2026-08")


def test_record_entry_period_boundary_converts_timezone(db):
    utc_plus_8 = timezone(timedelta(hours=8))
    created = datetime(2026, 8, 1, 2, 0, tzinfo=utc_plus_8)  # UTC 2026-07-31
    accepted = ledger_svc.record_entry(
        db,
        batch_id="B-TZ-OK",
        account_no="ACCT-TZ",
        amount_cents=10,
        period="2026-07",
        created_at=created,
    )
    rejected = ledger_svc.record_entry(
        db,
        batch_id="B-TZ-BAD",
        account_no="ACCT-TZ",
        amount_cents=10,
        period="2026-08",
        created_at=created,
    )
    db.commit()
    assert accepted["status"] == "accepted"
    assert rejected["status"] == "rejected"
    assert rejected["reason"] == "cross_period"


def test_reconcile_rejects_invalid_period_format(db, insert):
    db.execute("ALTER TABLE ledger_raw DROP CONSTRAINT ck_ledger_raw_period")
    insert(
        db,
        "ledger_raw",
        [
            {
                "batch_id": "B-BADFMT",
                "account_no": "ACCT-BAD",
                "amount_cents": 10,
                "period": "2026-13",
                "created_at": datetime(2026, 8, 2, 9, 0, tzinfo=timezone.utc),
            }
        ],
    )
    db.commit()
    result = ledger_svc.reconcile(db, metrics=_metrics())
    db.commit()
    assert result["rejected_batches"] == [
        {"batch_id": "B-BADFMT", "reason": "invalid_period"}
    ]
    assert db.execute("SELECT count(*) FROM ledger_entry").fetchone()[0] == 0
