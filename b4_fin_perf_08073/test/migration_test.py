from __future__ import annotations

from conftest import checks


def test_v1_v2_migration_up_down_up_on_empty_database(candidate_root):
    result = checks.run_check("migration", candidate_root)
    assert result["passed"], result
    detail = result["detail"]
    assert detail["up_down_up"] is True
    assert detail["steps"] == detail["expected_steps"]
    assert detail["tables_after_down"] == []
    assert set(checks.REQUIRED_TABLES).issubset(set(detail["tables_after_first_up"]))
    assert set(checks.REQUIRED_TABLES).issubset(set(detail["tables_after_second_up"]))


def test_v2_adds_composite_index_and_down_removes_it(candidate_root):
    result = checks.run_check("migration", candidate_root)
    assert result["passed"], result
    detail = result["detail"]
    first = detail["composite_indexes_first_up"]
    second = detail["composite_indexes_second_up"]
    assert first and second, detail
    for idx in first + second:
        assert idx["columns"][:3] == ["account_no", "period", "created_at"], idx
    assert detail["composite_indexes_after_v2_down"] == []


def test_migration_files_declare_up_and_down(candidate_root):
    for filename in ("V1__init.sql", "V2__add_balance_index.sql"):
        text = (candidate_root / "migrations" / filename).read_text(encoding="utf-8")
        up = checks._migration_section(text, "up").strip()
        down = checks._migration_section(text, "down").strip()
        assert up, f"{filename} 缺少 -- migrate:up"
        assert down, f"{filename} 缺少 -- migrate:down"
        assert checks._split_statements(up)
        assert checks._split_statements(down)


def test_workspace_baseline_v2_lacks_composite_index(workspace_root):
    text = (workspace_root / "migrations" / "V2__add_balance_index.sql").read_text(
        encoding="utf-8"
    )
    up = checks._migration_section(text, "up")
    assert "(account_no" not in up
    assert "(account_no, period, created_at" not in up
    assert "CREATE INDEX" in up
