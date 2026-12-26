from __future__ import annotations

import copy
import sqlite3

import pytest


def _table_names(db_path) -> list[str]:
    conn = sqlite3.connect(str(db_path))
    try:
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
        return [row[0] for row in rows]
    finally:
        conn.close()


def _index_names(db_path) -> list[str]:
    conn = sqlite3.connect(str(db_path))
    try:
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='index' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
        return [row[0] for row in rows]
    finally:
        conn.close()


def test_up_on_empty_database_creates_schema_rows_and_indexes(tmp_path, migrate_mod, seed_path, seed_data):
    db_path = tmp_path / "fresh.db"
    assert not db_path.exists()

    result = migrate_mod.up(db_path, seed_path=seed_path)

    assert result["status"] == "up"
    assert result["schema_version"] == migrate_mod.SCHEMA_VERSION
    expected_counts = {
        "advertisers": len(seed_data["advertisers"]),
        "campaigns": len(seed_data["campaigns"]),
        "impressions": len(seed_data["impressions"]),
    }
    assert result["row_counts"] == expected_counts

    conn = sqlite3.connect(str(db_path))
    try:
        for table, expected in expected_counts.items():
            actual = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            assert actual == expected
        versions = [row[0] for row in conn.execute("SELECT version FROM schema_migrations")]
        assert versions == [migrate_mod.SCHEMA_VERSION]
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        conn.close()

    assert set(_table_names(db_path)) == {
        "advertisers",
        "campaigns",
        "impressions",
        "pipeline_runs",
        "pipeline_logs",
        "schema_migrations",
    }
    indexes = set(_index_names(db_path))
    assert {
        "idx_impressions_campaign_time",
        "idx_impressions_impression_id",
        "idx_pipeline_logs_run_id",
    }.issubset(indexes)


def test_down_drops_all_tables_in_dependency_order(tmp_path, migrate_mod, seed_path):
    db_path = tmp_path / "ad_pipeline.db"
    migrate_mod.up(db_path, seed_path=seed_path)

    result = migrate_mod.down(db_path)

    assert result["status"] == "down"
    assert result["dropped_tables"] == [
        "pipeline_logs",
        "pipeline_runs",
        "impressions",
        "campaigns",
        "advertisers",
        "schema_migrations",
    ]
    assert _table_names(db_path) == []

    again = migrate_mod.down(db_path)
    assert again["dropped_tables"] == []
    assert again["remaining_tables"] == []


def test_up_rolls_back_on_duplicate_seed_key(tmp_path, migrate_mod, seed_path, seed_data):
    db_path = tmp_path / "duplicate.db"
    bad_seed = copy.deepcopy(seed_data)
    duplicate = copy.deepcopy(bad_seed["impressions"][0])
    duplicate["cost_cents"] = duplicate["cost_cents"] + 1
    bad_seed["impressions"].append(duplicate)

    with pytest.raises(migrate_mod.MigrationError, match="duplicate impression_id"):
        migrate_mod.up(db_path, seed=bad_seed, seed_path=seed_path)

    assert (not db_path.exists()) or _table_names(db_path) == []


def test_up_rolls_back_on_missing_foreign_key(tmp_path, migrate_mod, seed_path, seed_data):
    db_path = tmp_path / "missing_fk.db"
    bad_seed = copy.deepcopy(seed_data)
    orphan = copy.deepcopy(bad_seed["impressions"][0])
    orphan["impression_id"] = "imp-orphan-001"
    orphan["campaign_id"] = "cmp-does-not-exist"
    bad_seed["impressions"].append(orphan)

    with pytest.raises(migrate_mod.MigrationError, match="missing campaign_id"):
        migrate_mod.up(db_path, seed=bad_seed, seed_path=seed_path)

    assert (not db_path.exists()) or _table_names(db_path) == []


def test_up_rolls_back_on_campaign_with_missing_advertiser(tmp_path, migrate_mod, seed_path, seed_data):
    db_path = tmp_path / "missing_advertiser.db"
    bad_seed = copy.deepcopy(seed_data)
    bad_seed["campaigns"][0]["advertiser_id"] = "adv-does-not-exist"

    with pytest.raises(migrate_mod.MigrationError, match="missing advertiser_id"):
        migrate_mod.up(db_path, seed=bad_seed, seed_path=seed_path)

    assert (not db_path.exists()) or _table_names(db_path) == []


def test_up_refuses_existing_schema_without_modifying_rows(tmp_path, migrate_mod, seed_path, seed_data):
    db_path = tmp_path / "existing.db"
    migrate_mod.up(db_path, seed_path=seed_path)

    with pytest.raises(migrate_mod.MigrationError, match="already present"):
        migrate_mod.up(db_path, seed_path=seed_path)

    conn = sqlite3.connect(str(db_path))
    try:
        assert conn.execute("SELECT COUNT(*) FROM impressions").fetchone()[0] == len(seed_data["impressions"])
    finally:
        conn.close()
