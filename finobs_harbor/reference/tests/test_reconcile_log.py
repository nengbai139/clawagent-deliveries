from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

import pytest
from prometheus_client import CollectorRegistry

from app import ledger_svc, observe


def _messages(caplog) -> list[dict]:
    messages = []
    for record in caplog.records:
        if record.name != observe.LOGGER_NAME:
            continue
        text = record.getMessage()
        if text.startswith("{"):
            messages.append(json.loads(text))
    return messages


def test_reconcile_emits_structured_logs_for_each_outcome(caplog, seeded_db):
    caplog.set_level(logging.INFO, logger=observe.LOGGER_NAME)
    conn, _raw_rows, _history_rows = seeded_db
    metrics = observe.ReconcileMetrics(registry=CollectorRegistry())
    result = ledger_svc.reconcile(conn, trace_id="trace-log", metrics=metrics)
    conn.commit()

    messages = _messages(caplog)
    assert messages
    for message in messages:
        assert message["trace_id"] == "trace-log"
        assert isinstance(message["event"], str) and message["event"]
        assert isinstance(message["duration_ms"], (int, float))
        assert message["duration_ms"] >= 0
        assert message["timestamp"].endswith("Z")
        datetime.fromisoformat(message["timestamp"].replace("Z", "+00:00"))

    completed = [m for m in messages if m["event"] == "reconciliation.completed"]
    assert len(completed) == 1
    summary = completed[0]
    assert summary["total_batches"] == 9
    assert summary["accepted_batches"] == result["accepted_batches"]
    assert summary["rejected_batches"] == result["rejected_batches"]
    assert summary["accepted_amount_cents"] == result["accepted_amount_cents"]
    assert summary["error_rate"] == pytest.approx(5 / 9)
    assert summary["p95_ms"] == result["p95_ms"]

    rejection_logs = [
        m
        for m in messages
        if m["event"] in ("reconciliation.rejected", "ledger_entry.rejected")
    ]
    reasons = {m["batch_id"]: m["reason"] for m in rejection_logs}
    assert reasons == {
        "B-202608-D01": "duplicate_batch",
        "B-202608-D02": "duplicate_batch",
        "B-202608-X01": "cross_period",
        "B-202608-X02": "cross_period",
        "B-202609-X03": "cross_period",
    }
    duplicate_logs = [m for m in rejection_logs if m["event"] == "reconciliation.rejected"]
    assert {m["batch_id"] for m in duplicate_logs} == {"B-202608-D01", "B-202608-D02"}
    for message in duplicate_logs:
        assert message["reason"] == "duplicate_batch"
    warning_records = [
        r
        for r in caplog.records
        if r.name == observe.LOGGER_NAME and r.levelno == logging.WARNING
    ]
    assert len(warning_records) == 5
    accepted_logs = [m for m in messages if m["event"] == "ledger_entry.accepted"]
    assert {m["batch_id"] for m in accepted_logs} == set(result["accepted_batches"])
    for message in accepted_logs:
        assert isinstance(message["entry_id"], int)
        assert message["amount_cents"] > 0
    info_records = [
        r
        for r in caplog.records
        if r.name == observe.LOGGER_NAME and r.levelno == logging.INFO
    ]
    assert len(info_records) == 1 + len(accepted_logs)


def test_reconcile_generates_trace_id_when_missing(caplog, db):
    caplog.set_level(logging.INFO, logger=observe.LOGGER_NAME)
    metrics = observe.ReconcileMetrics(registry=CollectorRegistry())
    result = ledger_svc.reconcile(db, metrics=metrics)
    db.commit()
    assert len(result["trace_id"]) == 32
    completed = [
        m for m in _messages(caplog) if m["event"] == "reconciliation.completed"
    ]
    assert len(completed) == 1
    assert completed[0]["trace_id"] == result["trace_id"]
    assert completed[0]["total_batches"] == 0
    assert completed[0]["error_rate"] == 0.0


def test_reconcile_duration_rounding_and_result_keys_exact(caplog, db, monkeypatch):
    caplog.set_level(logging.INFO, logger=observe.LOGGER_NAME)
    ticks = iter([300.0, 300.1234567])
    monkeypatch.setattr(ledger_svc.time, "perf_counter", lambda: next(ticks))
    metrics = observe.ReconcileMetrics(registry=CollectorRegistry())
    result = ledger_svc.reconcile(db, trace_id="trace-dur", metrics=metrics)
    db.commit()
    assert set(result) == {
        "trace_id",
        "total_batches",
        "accepted_batches",
        "rejected_batches",
        "accepted_count",
        "rejected_count",
        "accepted_amount_cents",
        "error_rate",
        "p95_ms",
        "duration_ms",
    }
    assert result["trace_id"] == "trace-dur"
    assert result["duration_ms"] == 123.457
    assert result["p95_ms"] == pytest.approx(123.4567, abs=0.001)
    completed = [
        r
        for r in caplog.records
        if r.name == observe.LOGGER_NAME
        and json.loads(r.getMessage()).get("event") == "reconciliation.completed"
    ]
    assert len(completed) == 1
    assert completed[0].levelno == logging.INFO
    message = json.loads(completed[0].getMessage())
    assert message["duration_ms"] == 123.457
    assert message["p95_ms"] == pytest.approx(123.4567, abs=0.001)


def test_record_entry_logs_rejection(caplog, db):
    caplog.set_level(logging.INFO, logger=observe.LOGGER_NAME)
    ledger_svc.record_entry(
        db,
        batch_id="B-LOG-CROSS",
        account_no="ACCT-1",
        amount_cents=100,
        period="2026-07",
        created_at=datetime(2026, 8, 2, 9, 0, tzinfo=timezone.utc),
        trace_id="trace-cross",
    )
    messages = _messages(caplog)
    assert any(
        m["event"] == "ledger_entry.rejected"
        and m["batch_id"] == "B-LOG-CROSS"
        and m["reason"] == "cross_period"
        and m["trace_id"] == "trace-cross"
        and m["duration_ms"] >= 0
        for m in messages
    )


def test_record_entry_rejection_duration_level_and_event_exact(caplog, db, monkeypatch):
    caplog.set_level(logging.INFO, logger=observe.LOGGER_NAME)
    ticks = iter([100.0, 100.1234567])
    monkeypatch.setattr(ledger_svc.time, "perf_counter", lambda: next(ticks))
    result = ledger_svc.record_entry(
        db,
        batch_id="B-DURATION",
        account_no="ACCT-1",
        amount_cents=100,
        period="bad-period",
        created_at=datetime(2026, 8, 2, 9, 0, tzinfo=timezone.utc),
        trace_id="trace-duration",
    )
    assert result == {
        "status": "rejected",
        "batch_id": "B-DURATION",
        "reason": "invalid_period",
        "trace_id": "trace-duration",
        "duration_ms": 123.457,
    }
    records = [r for r in caplog.records if r.name == observe.LOGGER_NAME]
    assert len(records) == 1
    assert records[0].levelno == logging.WARNING
    message = json.loads(records[0].getMessage())
    assert message["event"] == "ledger_entry.rejected"
    assert message["duration_ms"] == 123.457
    assert message["batch_id"] == "B-DURATION"
    assert message["reason"] == "invalid_period"
    assert message["trace_id"] == "trace-duration"


def test_record_entry_acceptance_duration_level_and_event_exact(caplog, db, monkeypatch):
    caplog.set_level(logging.INFO, logger=observe.LOGGER_NAME)
    ticks = iter([200.0, 200.1234567])
    monkeypatch.setattr(ledger_svc.time, "perf_counter", lambda: next(ticks))
    result = ledger_svc.record_entry(
        db,
        batch_id="B-ACCEPT-DUR",
        account_no="ACCT-1",
        amount_cents=777,
        period="2026-08",
        created_at=datetime(2026, 8, 2, 9, 0, tzinfo=timezone.utc),
        trace_id="trace-accept-duration",
    )
    db.commit()
    assert set(result) == {
        "status",
        "batch_id",
        "entry_id",
        "amount_cents",
        "trace_id",
        "duration_ms",
    }
    assert result["status"] == "accepted"
    assert result["batch_id"] == "B-ACCEPT-DUR"
    assert result["amount_cents"] == 777
    assert result["trace_id"] == "trace-accept-duration"
    assert result["duration_ms"] == 123.457
    records = [r for r in caplog.records if r.name == observe.LOGGER_NAME]
    assert len(records) == 1
    assert records[0].levelno == logging.INFO
    message = json.loads(records[0].getMessage())
    assert message["event"] == "ledger_entry.accepted"
    assert message["duration_ms"] == 123.457
    assert message["batch_id"] == "B-ACCEPT-DUR"
    assert message["amount_cents"] == 777
    assert message["entry_id"] == result["entry_id"]
