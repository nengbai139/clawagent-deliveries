from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone

import numpy as np
import pytest


def _expected_metrics(seed_data: dict) -> list[dict]:
    campaigns = {row["campaign_id"]: row for row in seed_data["campaigns"]}
    buckets = {
        cid: {"impressions": 0, "clicks": 0, "conversions": 0, "cost_cents": 0}
        for cid in campaigns
    }
    for impression in seed_data["impressions"]:
        cid = impression["campaign_id"]
        if cid not in buckets:
            continue
        bucket = buckets[cid]
        bucket["impressions"] += 1
        bucket["clicks"] += impression["clicks"]
        bucket["conversions"] += impression["conversions"]
        bucket["cost_cents"] += impression["cost_cents"]

    expected = []
    for cid in sorted(campaigns):
        bucket = buckets[cid]
        if bucket["impressions"] == 0:
            continue
        campaign = campaigns[cid]
        expected.append(
            {
                "campaign_id": cid,
                "advertiser_id": campaign["advertiser_id"],
                "channel": campaign["channel"],
                "status": campaign["status"],
                "impressions": bucket["impressions"],
                "clicks": bucket["clicks"],
                "conversions": bucket["conversions"],
                "cost_cents": bucket["cost_cents"],
                "ctr": round(bucket["clicks"] / bucket["impressions"], 6),
                "cpa_cents": (
                    round(bucket["cost_cents"] / bucket["conversions"], 2)
                    if bucket["conversions"] > 0
                    else None
                ),
            }
        )
    return expected


def _migrated_db(tmp_path, migrate_mod, seed_path):
    db_path = tmp_path / "ad_pipeline.db"
    migrate_mod.up(db_path, seed_path=seed_path)
    return db_path


def _insert_impression(db_path, impression_id, campaign_id, cost_cents=100, clicks=0, conversions=0):
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute(
            "INSERT INTO impressions(impression_id, campaign_id, event_time, cost_cents, clicks, conversions) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (impression_id, campaign_id, "2026-12-05T23:59:59Z", cost_cents, clicks, conversions),
        )
        conn.commit()
    finally:
        conn.close()


def test_pipeline_end_to_end_aggregates_migrated_data(tmp_path, migrate_mod, pipeline_mod, seed_path, seed_data):
    db_path = _migrated_db(tmp_path, migrate_mod, seed_path)
    expected = _expected_metrics(seed_data)

    report = pipeline_mod.run_pipeline(db_path, now="2026-12-26T00:00:00Z")

    assert report["rounds"] == 5
    assert report["started_at"] == "2026-12-26T00:00:00Z"
    assert report["finished_at"] == "2026-12-26T00:00:00Z"
    assert report["metrics"] == expected
    assert len(report["metrics"]) == len(seed_data["campaigns"]) == 6
    assert report["diagnostics"]["total_rows"] == len(seed_data["impressions"]) == 60
    assert report["diagnostics"]["used_rows"] == 60
    assert report["diagnostics"]["skipped_rows"] == 0

    by_campaign = {m["campaign_id"]: m for m in report["metrics"]}
    assert by_campaign["cmp-003"]["conversions"] == 0
    assert by_campaign["cmp-003"]["cpa_cents"] is None
    assert by_campaign["cmp-001"]["cpa_cents"] == round(5900 / 22, 2)
    assert by_campaign["cmp-001"]["ctr"] == round(89 / 10, 6)

    total_impressions = sum(m["impressions"] for m in expected)
    total_clicks = sum(m["clicks"] for m in expected)
    total_conversions = sum(m["conversions"] for m in expected)
    total_cost_cents = sum(m["cost_cents"] for m in expected)

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        run = conn.execute("SELECT * FROM pipeline_runs WHERE run_id = ?", (report["run_id"],)).fetchone()
        assert run is not None
        assert run["rounds"] == 5
        assert run["campaign_count"] == len(expected)
        assert run["total_impressions"] == total_impressions
        assert run["total_clicks"] == total_clicks
        assert run["total_conversions"] == total_conversions
        assert run["total_cost_cents"] == total_cost_cents
        assert run["skipped_duplicates"] == 0
        assert run["skipped_missing_fk"] == 0
        assert run["started_at"] == "2026-12-26T00:00:00Z"
        assert run["finished_at"] == "2026-12-26T00:00:00Z"

        logs = conn.execute(
            "SELECT level, message, created_at FROM pipeline_logs WHERE run_id = ? ORDER BY log_id",
            (report["run_id"],),
        ).fetchall()
        assert len(logs) == report["logs_written"] == 1
        assert logs[0]["level"] == "INFO"
        assert logs[0]["message"] == "pipeline completed rounds=5 campaigns=6 impressions=60"
        assert logs[0]["created_at"] == "2026-12-26T00:00:00Z"
    finally:
        conn.close()


def test_pipeline_runs_five_rounds_and_reports_median_and_p95(
    tmp_path, migrate_mod, pipeline_mod, seed_path, seed_data, monkeypatch
):
    monkeypatch.delenv("AD_PIPELINE_ROUNDS", raising=False)
    db_path = _migrated_db(tmp_path, migrate_mod, seed_path)
    expected = _expected_metrics(seed_data)

    report = pipeline_mod.run_pipeline(db_path, now="2026-12-26T01:00:00Z")

    assert report["rounds"] == 5
    assert len(report["latencies_ms"]) == 5
    assert all(latency >= 0.0 for latency in report["latencies_ms"])
    expected_p95 = float(np.percentile(np.asarray(report["latencies_ms"], dtype=float), 95))
    assert report["p95_latency_ms"] == pytest.approx(expected_p95)
    assert report["metrics"] == expected

    conn = sqlite3.connect(str(db_path))
    try:
        stored_rounds, stored_p95 = conn.execute(
            "SELECT rounds, p95_latency_ms FROM pipeline_runs WHERE run_id = ?", (report["run_id"],)
        ).fetchone()
        assert stored_rounds == 5
        assert stored_p95 == pytest.approx(expected_p95)
    finally:
        conn.close()

    custom = pipeline_mod.run_pipeline(db_path, rounds=3, now="2026-12-26T01:05:00Z")
    assert custom["rounds"] == 3
    assert len(custom["latencies_ms"]) == 3
    assert custom["metrics"] == expected


def test_pipeline_env_rounds_override_and_input_validation(
    tmp_path, migrate_mod, pipeline_mod, seed_path, monkeypatch
):
    db_path = _migrated_db(tmp_path, migrate_mod, seed_path)

    monkeypatch.setenv("AD_PIPELINE_ROUNDS", "3")
    overridden = pipeline_mod.run_pipeline(db_path, now="2026-12-26T02:00:00Z")
    assert overridden["rounds"] == 3
    assert len(overridden["latencies_ms"]) == 3

    monkeypatch.setenv("AD_PIPELINE_ROUNDS", "1")
    single = pipeline_mod.run_pipeline(db_path, now="2026-12-26T02:05:00Z")
    assert single["rounds"] == 1
    assert len(single["latencies_ms"]) == 1

    monkeypatch.setenv("AD_PIPELINE_ROUNDS", "0")
    with pytest.raises(ValueError, match="AD_PIPELINE_ROUNDS"):
        pipeline_mod.run_pipeline(db_path)

    monkeypatch.setenv("AD_PIPELINE_ROUNDS", "abc")
    with pytest.raises(ValueError, match="integer"):
        pipeline_mod.run_pipeline(db_path)

    monkeypatch.setenv("AD_PIPELINE_ROUNDS", "   ")
    whitespace = pipeline_mod.run_pipeline(db_path, now="2026-12-26T02:10:00Z")
    assert whitespace["rounds"] == 5

    for bad_rounds in (0, -2, True, 1.5):
        with pytest.raises(ValueError, match="positive integer"):
            pipeline_mod.run_pipeline(db_path, rounds=bad_rounds)

    with pytest.raises(FileNotFoundError, match="database not found"):
        pipeline_mod.run_pipeline(tmp_path / "missing.db")


def test_pipeline_empty_tables_returns_empty_aggregation_without_error(
    tmp_path, migrate_mod, pipeline_mod, seed_path
):
    db_path = tmp_path / "empty_pipeline.db"
    migrate_mod.up(
        db_path,
        seed={"advertisers": [], "campaigns": [], "impressions": []},
        seed_path=seed_path,
    )

    report = pipeline_mod.run_pipeline(db_path, now="2026-12-26T03:00:00Z")

    assert report["metrics"] == []
    assert report["rounds"] == 5
    assert report["diagnostics"]["total_rows"] == 0
    assert report["diagnostics"]["used_rows"] == 0
    assert report["diagnostics"]["skipped_rows"] == 0
    assert report["diagnostics"]["duplicate_impression_ids"] == []
    assert report["diagnostics"]["missing_campaign_ids"] == []
    assert report["logs_written"] == 1

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        run = conn.execute(
            "SELECT campaign_count, total_impressions, total_clicks, total_conversions, total_cost_cents "
            "FROM pipeline_runs WHERE run_id = ?",
            (report["run_id"],),
        ).fetchone()
        assert tuple(run) == (0, 0, 0, 0, 0)
        message = conn.execute(
            "SELECT message FROM pipeline_logs WHERE run_id = ?", (report["run_id"],)
        ).fetchone()[0]
        assert message == "pipeline completed rounds=5 campaigns=0 impressions=0"
    finally:
        conn.close()


def test_pipeline_skips_duplicate_impression_ids_and_logs_warning(
    tmp_path, migrate_mod, pipeline_mod, seed_path, seed_data
):
    db_path = _migrated_db(tmp_path, migrate_mod, seed_path)
    first = seed_data["impressions"][0]
    duplicate_id = first["impression_id"]
    _insert_impression(
        db_path,
        impression_id=duplicate_id,
        campaign_id=first["campaign_id"],
        cost_cents=first["cost_cents"] + 999,
        clicks=99,
        conversions=9,
    )
    expected = _expected_metrics(seed_data)

    report = pipeline_mod.run_pipeline(db_path, now="2026-12-26T04:00:00Z")

    assert report["metrics"] == expected
    assert report["diagnostics"]["total_rows"] == len(seed_data["impressions"]) + 1
    assert report["diagnostics"]["used_rows"] == len(seed_data["impressions"])
    assert report["diagnostics"]["skipped_rows"] == 1
    assert report["diagnostics"]["skipped_duplicates"] == 1
    assert report["diagnostics"]["duplicate_impression_ids"] == [duplicate_id]
    assert report["diagnostics"]["missing_campaign_ids"] == []
    assert report["logs_written"] == 2

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        run = conn.execute(
            "SELECT skipped_duplicates, skipped_missing_fk, total_impressions FROM pipeline_runs "
            "WHERE run_id = ?",
            (report["run_id"],),
        ).fetchone()
        assert tuple(run) == (1, 0, len(seed_data["impressions"]))
        logs = conn.execute(
            "SELECT level, message FROM pipeline_logs WHERE run_id = ? ORDER BY log_id",
            (report["run_id"],),
        ).fetchall()
        assert [(row["level"], row["message"]) for row in logs] == [
            ("WARNING", f"skipped duplicate impression_id={duplicate_id}"),
            ("INFO", "pipeline completed rounds=5 campaigns=6 impressions=60"),
        ]
    finally:
        conn.close()


def test_pipeline_skips_missing_campaign_foreign_keys_and_logs_warning(
    tmp_path, migrate_mod, pipeline_mod, seed_path, seed_data
):
    db_path = _migrated_db(tmp_path, migrate_mod, seed_path)
    _insert_impression(
        db_path,
        impression_id="imp-orphan-001",
        campaign_id="cmp-missing-404",
        cost_cents=700,
        clicks=5,
        conversions=1,
    )
    expected = _expected_metrics(seed_data)

    report = pipeline_mod.run_pipeline(db_path, now="2026-12-26T05:00:00Z")

    assert report["metrics"] == expected
    assert report["diagnostics"]["total_rows"] == len(seed_data["impressions"]) + 1
    assert report["diagnostics"]["used_rows"] == len(seed_data["impressions"])
    assert report["diagnostics"]["skipped_rows"] == 1
    assert report["diagnostics"]["skipped_duplicates"] == 0
    assert report["diagnostics"]["skipped_missing_fk_rows"] == 1
    assert report["diagnostics"]["missing_campaign_ids"] == ["cmp-missing-404"]
    assert report["diagnostics"]["duplicate_impression_ids"] == []
    assert report["logs_written"] == 2

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        run = conn.execute(
            "SELECT skipped_duplicates, skipped_missing_fk, total_impressions FROM pipeline_runs "
            "WHERE run_id = ?",
            (report["run_id"],),
        ).fetchone()
        assert tuple(run) == (0, 1, len(seed_data["impressions"]))
        logs = conn.execute(
            "SELECT level, message FROM pipeline_logs WHERE run_id = ? ORDER BY log_id",
            (report["run_id"],),
        ).fetchall()
        assert [(row["level"], row["message"]) for row in logs] == [
            ("WARNING", "skipped impressions with missing campaign_id=cmp-missing-404"),
            ("INFO", "pipeline completed rounds=5 campaigns=6 impressions=60"),
        ]
    finally:
        conn.close()


def test_pipeline_is_idempotent_and_appends_run_records(tmp_path, migrate_mod, pipeline_mod, seed_path):
    db_path = _migrated_db(tmp_path, migrate_mod, seed_path)

    first = pipeline_mod.run_pipeline(db_path, now="2026-12-26T06:00:00Z")
    second = pipeline_mod.run_pipeline(db_path, now="2026-12-26T06:05:00Z")

    assert first["run_id"] == 1
    assert second["run_id"] == 2
    assert first["metrics"] == second["metrics"]
    assert first["diagnostics"] == second["diagnostics"]

    conn = sqlite3.connect(str(db_path))
    try:
        run_count = conn.execute("SELECT COUNT(*) FROM pipeline_runs").fetchone()[0]
        log_count = conn.execute("SELECT COUNT(*) FROM pipeline_logs").fetchone()[0]
        assert run_count == 2
        assert log_count == first["logs_written"] + second["logs_written"] == 2
    finally:
        conn.close()


def test_compute_p95_uses_numpy_percentile(pipeline_mod):
    values = [float(i) for i in range(1, 21)]
    expected = float(np.percentile(np.asarray(values, dtype=float), 95))
    assert pipeline_mod.compute_p95(values) == pytest.approx(expected)
    assert pipeline_mod.compute_p95([]) == 0.0
    assert pipeline_mod.compute_p95([7.5]) == pytest.approx(7.5)


def test_pipeline_latency_measurement_uses_clock_and_clamps_negative(tmp_path, migrate_mod, pipeline_mod, seed_path):
    db_path = _migrated_db(tmp_path, migrate_mod, seed_path)

    ticks = iter([1.0, 1.01, 2.0, 2.02])
    report = pipeline_mod.run_pipeline(
        db_path,
        rounds=2,
        clock=lambda: next(ticks),
        now="2026-12-26T07:00:00Z",
    )
    assert report["latencies_ms"][0] == pytest.approx(10.0)
    assert report["latencies_ms"][1] == pytest.approx(20.0)
    expected_p95 = float(np.percentile(np.asarray([10.0, 20.0]), 95))
    assert report["p95_latency_ms"] == pytest.approx(expected_p95)

    negative_ticks = iter([5.0, 4.99, 3.0, 3.0])
    clamped = pipeline_mod.run_pipeline(
        db_path,
        rounds=2,
        clock=lambda: next(negative_ticks),
        now="2026-12-26T07:05:00Z",
    )
    assert clamped["latencies_ms"] == [pytest.approx(0.0), pytest.approx(0.0)]
    assert clamped["p95_latency_ms"] == pytest.approx(0.0)


def test_pipeline_single_impression_ctr_and_cpa_edge_cases(tmp_path, migrate_mod, pipeline_mod, seed_path):
    db_path = tmp_path / "small.db"
    seed = {
        "advertisers": [
            {"advertiser_id": "adv-small", "name": "小样本虚构广告主", "created_at": "2026-12-01T00:00:00Z"}
        ],
        "campaigns": [
            {
                "campaign_id": "cmp-zero-conv",
                "advertiser_id": "adv-small",
                "name": "零转化计划",
                "channel": "feed",
                "status": "active",
                "daily_budget_cents": 10000,
            },
            {
                "campaign_id": "cmp-single",
                "advertiser_id": "adv-small",
                "name": "单曝光计划",
                "channel": "search",
                "status": "active",
                "daily_budget_cents": 10000,
            },
        ],
        "impressions": [
            {
                "impression_id": "imp-small-1",
                "campaign_id": "cmp-zero-conv",
                "event_time": "2026-12-02T00:00:00Z",
                "cost_cents": 100,
                "clicks": 1,
                "conversions": 0,
            },
            {
                "impression_id": "imp-small-2",
                "campaign_id": "cmp-zero-conv",
                "event_time": "2026-12-02T00:00:01Z",
                "cost_cents": 100,
                "clicks": 0,
                "conversions": 0,
            },
            {
                "impression_id": "imp-small-3",
                "campaign_id": "cmp-zero-conv",
                "event_time": "2026-12-02T00:00:02Z",
                "cost_cents": 100,
                "clicks": 0,
                "conversions": 0,
            },
            {
                "impression_id": "imp-small-4",
                "campaign_id": "cmp-single",
                "event_time": "2026-12-02T00:00:03Z",
                "cost_cents": 100,
                "clicks": 1,
                "conversions": 1,
            },
        ],
    }
    migrate_mod.up(db_path, seed=seed, seed_path=seed_path)

    report = pipeline_mod.run_pipeline(db_path, rounds=1, now="2026-12-26T08:00:00Z")

    metrics = {m["campaign_id"]: m for m in report["metrics"]}
    assert metrics["cmp-zero-conv"]["impressions"] == 3
    assert metrics["cmp-zero-conv"]["ctr"] == pytest.approx(0.333333)
    assert metrics["cmp-zero-conv"]["cpa_cents"] is None
    assert metrics["cmp-single"]["impressions"] == 1
    assert metrics["cmp-single"]["ctr"] == pytest.approx(1.0)
    assert metrics["cmp-single"]["cpa_cents"] == pytest.approx(100.0)


def test_pipeline_default_timestamps_use_utc_second_precision(
    tmp_path, migrate_mod, pipeline_mod, seed_path
):
    db_path = _migrated_db(tmp_path, migrate_mod, seed_path)

    default_report = pipeline_mod.run_pipeline(db_path)
    for key in ("started_at", "finished_at"):
        value = default_report[key]
        assert value.endswith("Z")
        assert "." not in value
        datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")

    fixed_now = datetime(2026, 12, 26, 10, 30, 45, 123456, tzinfo=timezone.utc)
    fixed_report = pipeline_mod.run_pipeline(db_path, now=fixed_now)
    assert fixed_report["started_at"] == "2026-12-26T10:30:45Z"
    assert fixed_report["finished_at"] == "2026-12-26T10:30:45Z"


def test_pipeline_cli_run_and_error_handling(tmp_path, migrate_mod, pipeline_mod, seed_path, capsys):
    db_path = _migrated_db(tmp_path, migrate_mod, seed_path)

    exit_code = pipeline_mod.main(["run", "--db", str(db_path), "--rounds", "2"])
    assert exit_code == 0
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["rounds"] == 2
    assert len(payload["metrics"]) == 6
    assert list(payload.keys()) == sorted(payload.keys())

    missing_path = tmp_path / "不存在.db"
    error_code = pipeline_mod.main(["run", "--db", str(missing_path)])
    assert error_code == 2
    err = capsys.readouterr().err
    assert "database not found" in err
    assert "不存在.db" in err

    with pytest.raises(SystemExit):
        pipeline_mod.main([])
    with pytest.raises(SystemExit):
        pipeline_mod.main(["run"])
