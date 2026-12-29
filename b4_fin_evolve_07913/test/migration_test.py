from __future__ import annotations

from conftest import checks


def test_v1_v2_migration_up_down_up_on_empty_database(workspace_root, candidate_src):
    result = checks.run_check("migration", workspace_root, candidate_src)
    assert result["passed"], result
    detail = result["detail"]
    assert detail["up_down_up"] is True
    assert set(checks.REQUIRED_TABLES).issubset(set(detail["tables_after_first_up"]))
    assert detail["tables_after_down"] == []
    assert set(checks.REQUIRED_TABLES).issubset(set(detail["tables_after_second_up"]))
    assert detail["steps"] == [
        "V1__init.sql:up",
        "V2__add_balance_constraint.sql:up",
        "V2__add_balance_constraint.sql:down",
        "V1__init.sql:down",
        "V1__init.sql:up",
        "V2__add_balance_constraint.sql:up",
    ]


def test_v2_adds_unique_balance_constraint(workspace_root, candidate_src):
    result = checks.run_check("migration", workspace_root, candidate_src)
    assert result["passed"], result
    detail = result["detail"]
    first = detail["balance_unique_columns_after_first_up"]
    second = detail["balance_unique_columns_after_second_up"]
    assert any(set(cols) == {"account_no", "period"} for cols in first), first
    assert any(set(cols) == {"account_no", "period"} for cols in second), second
    assert detail["unique_constraint_present"] is True


def test_migration_files_declare_up_and_down(workspace_root):
    for filename in ("V1__init.sql", "V2__add_balance_constraint.sql"):
        text = (workspace_root / "migrations" / filename).read_text(encoding="utf-8")
        up = checks._migration_section(text, "up").strip()
        down = checks._migration_section(text, "down").strip()
        assert up, f"{filename} 缺少 -- migrate:up"
        assert down, f"{filename} 缺少 -- migrate:down"
        assert checks._split_statements(up)
        assert checks._split_statements(down)


def test_schema_sql_is_base_structure_without_balance_unique_constraint(workspace_root):
    text = (workspace_root / "schema.sql").read_text(encoding="utf-8")
    for table in checks.REQUIRED_TABLES:
        assert f"CREATE TABLE {table}" in text
    assert "uq_account_balance_account_period" not in text
    assert "UNIQUE (account_no, period)" not in text
