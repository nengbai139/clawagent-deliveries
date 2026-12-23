"""查询路径正确性、预计算列、批量 IN 与查询次数上界。"""

from __future__ import annotations

import math

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from task.tests.support import oracle_summary


def test_summary_matches_observation_oracle(db_engine, solution):
    qp = solution.query_path
    with db_engine.connect() as conn:
        for pid in range(1, 31):
            summary = qp.get_patient_summary(conn, pid)
            assert summary is not None
            expected_count, expected_last = oracle_summary(conn, pid)
            assert summary["obs_count"] == expected_count
            assert summary["last_obs_ts"] == expected_last
            assert summary["mrn"].startswith("MRN-TEST-")


def test_unknown_patient_summary_returns_none(db_engine, solution):
    with db_engine.connect() as conn:
        assert solution.query_path.get_patient_summary(conn, 999999) is None


def test_refresh_all_summaries_repairs_drifted_columns(db_engine, solution):
    qp = solution.query_path
    with db_engine.begin() as conn:
        conn.execute(text("UPDATE patients SET obs_count = 0, last_obs_ts = NULL"))
    with db_engine.connect() as conn:
        assert qp.get_patient_summary(conn, 1)["obs_count"] == 0

    with db_engine.begin() as conn:
        updated = qp.refresh_all_summaries(conn)
    assert updated == 30

    with db_engine.connect() as conn:
        for pid in range(1, 31):
            summary = qp.get_patient_summary(conn, pid)
            assert (summary["obs_count"], summary["last_obs_ts"]) == oracle_summary(conn, pid)


def test_refresh_single_patient_summary(db_engine, solution):
    qp = solution.query_path
    with db_engine.begin() as conn:
        conn.execute(
            text("UPDATE patients SET obs_count = 12345, last_obs_ts = NULL WHERE id = 7")
        )
    with db_engine.begin() as conn:
        repaired = qp.refresh_patient_summary(conn, 7)
    with db_engine.connect() as conn:
        assert (
            repaired["obs_count"],
            repaired["last_obs_ts"],
        ) == oracle_summary(conn, 7)


def test_batch_summaries_single_query_and_missing_ids(db_engine, solution, counter):
    qp = solution.query_path
    requested = list(range(1, 31)) + [999999, 1]
    counter.reset()
    with db_engine.connect() as conn:
        result = qp.get_patient_summaries(conn, requested)
    assert set(result) == set(range(1, 31))
    assert 999999 not in result
    assert counter.count == 1


def test_batch_summaries_chunking_bounds_parameters(db_engine, solution, counter):
    qp = solution.query_path
    chunk_size = 4
    requested = list(range(1, 31))
    counter.reset()
    with db_engine.connect() as conn:
        result = qp.get_patient_summaries(conn, requested, chunk_size=chunk_size)
    assert len(result) == 30
    assert counter.count == math.ceil(len(requested) / chunk_size)
    assert max(counter.parameter_counts) <= chunk_size


def test_batch_summaries_empty_input_is_zero_queries(db_engine, solution, counter):
    counter.reset()
    with db_engine.connect() as conn:
        assert solution.query_path.get_patient_summaries(conn, []) == {}
    assert counter.count == 0


def test_detail_returns_bounded_sorted_recent_observations(db_engine, solution, settings, counter):
    qp = solution.query_path
    counter.reset()
    with db_engine.connect() as conn:
        detail = qp.get_patient_detail(conn, 1, recent_limit=settings.recent_obs_limit)
    assert detail is not None
    assert detail["summary"]["id"] == 1
    recent = detail["recent_observations"]
    assert len(recent) == settings.recent_obs_limit
    timestamps = [(row["observed_at"], row["id"]) for row in recent]
    assert timestamps == sorted(timestamps, reverse=True)
    assert counter.count == 2  # 1 条摘要 + 1 条最近观测（非 N+1）


def test_record_observation_updates_summary_and_last_ts(db_engine, solution):
    qp = solution.query_path
    with db_engine.connect() as conn:
        before = qp.get_patient_summary(conn, 3)
    new_id = 900001
    later_ts = "2099-12-31T23:59:59Z"
    with db_engine.begin() as conn:
        after = qp.record_observation(
            conn,
            observation_id=new_id,
            patient_id=3,
            encounter_id=5,
            code="HR",
            value=72.0,
            unit="bpm",
            observed_at=later_ts,
        )
    assert after["obs_count"] == before["obs_count"] + 1
    assert after["last_obs_ts"] == later_ts

    earlier_ts = "2000-01-01T00:00:00Z"
    with db_engine.begin() as conn:
        after2 = qp.record_observation(
            conn,
            observation_id=new_id + 1,
            patient_id=3,
            encounter_id=5,
            code="HR",
            value=70.0,
            unit="bpm",
            observed_at=earlier_ts,
        )
    assert after2["obs_count"] == before["obs_count"] + 2
    assert after2["last_obs_ts"] == later_ts
    with db_engine.connect() as conn:
        assert qp.get_patient_summary(conn, 3)["last_obs_ts"] == later_ts


def test_record_observation_unknown_patient_raises(db_engine, solution):
    with pytest.raises(IntegrityError):
        with db_engine.begin() as conn:
            solution.query_path.record_observation(
                conn,
                observation_id=900100,
                patient_id=999999,
                encounter_id=1,
                code="HR",
                value=70.0,
                unit="bpm",
                observed_at="2026-12-01T00:00:00Z",
            )
