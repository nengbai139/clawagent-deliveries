"""验收标准 1/2：全新空库迁移 up/down/up 与虚构种子数据。"""

from __future__ import annotations

import hashlib

from sqlalchemy import inspect, text

from scripts.generate_seed import build_seed_sql
from task.migrations import runner
from task.tests.support import oracle_summary

BUSINESS_TABLES = {"patients", "encounters", "observations"}
ALL_TABLES = BUSINESS_TABLES | {"schema_migrations"}


def test_fresh_database_up_records_versions_and_schema(fresh_engine):
    insp = inspect(fresh_engine)
    assert insp.get_table_names() == []

    applied = runner.run_up(fresh_engine, seed=False)

    assert applied == ["0001"]
    insp = inspect(fresh_engine)
    assert set(insp.get_table_names()) == ALL_TABLES
    assert runner.applied_versions(fresh_engine) == ["0001"]

    patient_cols = {c["name"] for c in insp.get_columns("patients")}
    assert {"id", "mrn", "full_name", "obs_count", "last_obs_ts", "ward"} <= patient_cols
    obs_cols = {c["name"] for c in insp.get_columns("observations")}
    assert {"id", "patient_id", "encounter_id", "code", "value", "unit", "observed_at"} <= obs_cols

    obs_indexes = {idx["name"] for idx in insp.get_indexes("observations")}
    assert "idx_observations_patient_id" in obs_indexes
    assert "idx_observations_patient_observed_at" in obs_indexes


def test_down_removes_all_tables_and_reup_succeeds(fresh_engine):
    runner.run_up(fresh_engine, seed=True)
    assert runner.applied_versions(fresh_engine) == ["0001", "0002"]

    reverted = runner.run_down(fresh_engine)

    assert reverted == ["0002", "0001"]
    assert inspect(fresh_engine).get_table_names() == []
    assert runner.applied_versions(fresh_engine) == []

    assert runner.run_up(fresh_engine, seed=False) == ["0001"]
    assert runner.applied_versions(fresh_engine) == ["0001"]
    assert set(inspect(fresh_engine).get_table_names()) == ALL_TABLES


def test_seed_is_deterministic_and_fictional(fresh_engine):
    committed = open(runner.MIGRATIONS_DIR / "002_seed.sql", encoding="utf-8").read()
    generated = build_seed_sql()
    assert committed == generated
    assert hashlib.sha256(committed.encode("utf-8")).hexdigest() == hashlib.sha256(
        generated.encode("utf-8")
    ).hexdigest()

    runner.run_up(fresh_engine, seed=True)
    assert runner.applied_versions(fresh_engine) == ["0001", "0002"]

    with fresh_engine.connect() as conn:
        counts = {
            t: conn.execute(text(f"SELECT COUNT(*) FROM {t}")).scalar_one()
            for t in BUSINESS_TABLES
        }
        names = [r[0] for r in conn.execute(text("SELECT full_name FROM patients"))]
        mrns = [r[0] for r in conn.execute(text("SELECT mrn FROM patients"))]
        for pid in range(1, counts["patients"] + 1):
            row = conn.execute(
                text("SELECT obs_count, last_obs_ts FROM patients WHERE id = :pid"),
                {"pid": pid},
            ).one()
            assert (row[0], row[1]) == oracle_summary(conn, pid)
        fk_violations = conn.execute(text("PRAGMA foreign_key_check")).fetchall()

    assert counts == {"patients": 30, "encounters": 60, "observations": 3000}
    assert all(name.startswith("TEST-PATIENT-") for name in names)
    assert all(mrn.startswith("MRN-TEST-") for mrn in mrns)
    assert fk_violations == []


def test_seed_down_clears_rows_without_dropping_schema(fresh_engine):
    runner.run_up(fresh_engine, seed=True)
    with fresh_engine.begin() as conn:
        statements = runner._exec_sql_file(
            conn, runner.MIGRATIONS_DIR / "002_seed_down.sql"
        )
    assert statements >= 3
    with fresh_engine.connect() as conn:
        for table in BUSINESS_TABLES:
            assert conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one() == 0
    assert set(inspect(fresh_engine).get_table_names()) == ALL_TABLES


def test_migration_verify_roundtrip_on_empty_database(tmp_path):
    url = f"sqlite+pysqlite:///{tmp_path / 'verify.db'}"
    result = runner.verify_roundtrip(url)
    assert result["initial_tables"] == []
    assert result["up_applied"] == ["0001", "0002"]
    assert result["versions_after_up"] == ["0001", "0002"]
    assert result["row_counts"] == {
        "patients": 30,
        "encounters": 60,
        "observations": 3000,
    }
    assert result["fk_violations"] == 0
    assert result["summary_drift_rows"] == 0
    assert result["down_reverted"] == ["0002", "0001"]
    assert result["after_down_tables"] == []
    assert result["up_again"] == ["0001"]
    assert result["versions_after_reup"] == ["0001"]
