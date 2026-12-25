"""Acceptance: configuration carrier, environment overrides, retry budget and P95 rule."""
from __future__ import annotations

import dataclasses

import psycopg2
import pytest

from tests.conftest import execute, fetch_one


def test_env_overrides_change_runtime_config_and_timeouts(seeded_db, monkeypatch):
    from solution import db
    from solution.config import Config

    dsn = seeded_db["dsn"]
    monkeypatch.setenv("ECOM_DATABASE_URL", dsn)
    monkeypatch.setenv("ECOM_STATEMENT_TIMEOUT_MS", "4500")
    monkeypatch.setenv("ECOM_LOCK_TIMEOUT_MS", "2500")
    monkeypatch.setenv("ECOM_MAX_RETRIES", "1")
    monkeypatch.setenv("ECOM_RETRY_BACKOFF_SECONDS", "0.001")
    monkeypatch.setenv("ECOM_P95_SAMPLE_SIZE", "50")
    monkeypatch.setenv("ECOM_P95_RANK", "48")
    monkeypatch.setenv("ECOM_P95_MAX_MS", "1234.5")
    monkeypatch.setenv("ECOM_MAX_ERROR_RATE", "0.04")
    monkeypatch.setenv("ECOM_MIN_CORRECTNESS", "0.96")

    cfg = Config.from_env()
    assert cfg.database_url == dsn
    assert cfg.statement_timeout_ms == 4500
    assert cfg.lock_timeout_ms == 2500
    assert cfg.max_retries == 1
    assert cfg.retry_backoff_seconds == 0.001
    assert cfg.p95_sample_size == 50
    assert cfg.p95_rank == 48
    assert cfg.p95_max_ms == 1234.5
    assert cfg.max_error_rate == 0.04
    assert cfg.min_correctness == 0.96

    conn = db.connect(cfg.database_url, cfg)
    try:
        stmt = fetch_one(dsn, "SELECT 1")  # keep fixture exercised
        assert stmt == (1,)
        with conn.cursor() as cur:
            cur.execute("SELECT setting FROM pg_settings WHERE name = 'statement_timeout'")
            assert cur.fetchone()[0] == "4500"
            cur.execute("SELECT setting FROM pg_settings WHERE name = 'lock_timeout'")
            assert cur.fetchone()[0] == "2500"
    finally:
        conn.close()

    # Retry budget: max_retries=1 => 1 initial attempt + 1 retry = 2 calls.
    calls = {"n": 0}

    def always_conflict(conn):
        calls["n"] += 1
        raise psycopg2.errors.SerializationFailure("simulated serialization failure")

    with pytest.raises(psycopg2.errors.SerializationFailure):
        db.run_transaction(dsn, always_conflict, cfg)
    assert calls["n"] == 2

    # max_retries=2 => third attempt succeeds, business result is returned.
    ok_cfg = dataclasses.replace(cfg, max_retries=2)
    calls2 = {"n": 0}

    def flaky(conn):
        calls2["n"] += 1
        if calls2["n"] < 3:
            raise psycopg2.errors.DeadlockDetected("simulated deadlock")
        return "recovered"

    assert db.run_transaction(dsn, flaky, ok_cfg) == "recovered"
    assert calls2["n"] == 3


def test_p95_uses_48th_of_50_samples():
    from solution.config import Config

    cfg = Config.from_env()
    samples = [float((index * 37) % 50) for index in range(50)]
    ordered = sorted(samples)
    observed = cfg.p95(samples)
    assert observed == ordered[47]
    assert observed == 47.0
    assert observed != ordered[49]
    assert observed != ordered[24]

    # Rank is fixed at 48 regardless of extra samples.
    extra = [float(value) for value in range(70)]
    assert cfg.p95(extra) == 47.0

    with pytest.raises(ValueError):
        cfg.p95([1.0] * 49)
    with pytest.raises(ValueError):
        cfg.p95([])


def test_no_hardcoded_runtime_parameters_outside_config():
    from tools.check_no_hardcoded_config import scan_solution

    report = scan_solution()
    assert report["excluded"] == ["config.py"]
    assert set(report["scanned_files"]) >= {"app.py", "db.py", "inventory.py", "ledger.py"}
    assert report["findings"] == [], f"hardcoded parameters found outside config.py: {report['findings']}"


def test_explicit_config_does_not_read_invalid_environment(seeded_db, monkeypatch):
    from solution import app, db, inventory
    from solution.config import Config

    dsn = seeded_db["dsn"]
    monkeypatch.setenv("ECOM_STATEMENT_TIMEOUT_MS", "not-an-int")
    monkeypatch.setenv("ECOM_LOCK_TIMEOUT_MS", "not-an-int")
    monkeypatch.setenv("ECOM_MAX_RETRIES", "not-an-int")
    monkeypatch.setenv("ECOM_P95_SAMPLE_SIZE", "not-an-int")
    monkeypatch.setenv("ECOM_DATABASE_URL", "postgresql://invalid.invalid/none")

    cfg = Config()  # explicit defaults; must not consult the environment
    execute(
        dsn,
        "INSERT INTO users (id, email, display_name, membership_seq) VALUES (%s, %s, %s, 0)",
        (7100, "explicit-config@example.test", "Explicit Config Synthetic"),
    )
    assert inventory.reserve(dsn, 2001, 1, config=cfg) == 9
    conn = db.connect(dsn, cfg)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
            assert cur.fetchone() == (1,)
    finally:
        conn.close()
    result = app.create_order(dsn, 7100, 2001, 1, config=cfg)
    assert result["remaining_stock"] == 8
    assert result["membership_seq"] == 1


def test_retry_backoff_scales_linearly_and_connection_is_closed(seeded_db, monkeypatch):
    from solution import db
    from solution.config import Config

    dsn = seeded_db["dsn"]
    sleeps: list[float] = []
    monkeypatch.setattr(db.time, "sleep", lambda seconds: sleeps.append(seconds))
    cfg = Config(max_retries=2, retry_backoff_seconds=0.25)
    calls = {"n": 0}
    captured: dict = {}

    def flaky(conn):
        calls["n"] += 1
        captured["conn"] = conn
        if calls["n"] < 3:
            raise psycopg2.errors.SerializationFailure("simulated")
        return "ok"

    assert db.run_transaction(dsn, flaky, cfg) == "ok"
    assert calls["n"] == 3
    assert sleeps == [0.25, 0.5]
    assert captured["conn"].closed != 0
