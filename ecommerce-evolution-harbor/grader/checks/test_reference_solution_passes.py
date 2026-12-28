"""验收标准 2（后半）：参考解通过全部判例；迁移 down 可回到初始骨架。"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from grader.checks.runner import discover_migrations, INIT_SQL
from grader.local_fallback import make_backend

ROOT = Path(__file__).resolve().parents[2]


def _run_grade(*extra: str) -> tuple[int, dict]:
    completed = subprocess.run(
        [
            sys.executable,
            str(ROOT / "grader/grade.py"),
            "--reference",
            "--backend",
            "sqlite",
            "--json",
            *extra,
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=180,
    )
    payload = json.loads(completed.stdout)
    return completed.returncode, payload


def test_reference_solution_passes() -> None:
    returncode, payload = _run_grade()
    assert returncode == 0, json.dumps(payload, ensure_ascii=False, indent=2)
    assert payload["passed"] is True
    assert payload["checks_failed"] == 0
    assert payload["checks_total"] == payload["checks_passed"] == 9
    by_name = {item["name"]: item for item in payload["checks"]}
    for name in (
        "r1_migrations_present",
        "r1_schema_orders",
        "r1_order_lifecycle",
        "r2_schema_order_events",
        "r2_audit_events",
        "r3_schema_inventory",
        "r3_inventory_lifecycle",
        "r3_concurrent_no_oversell",
        "migrations_rollback",
    ):
        assert by_name[name]["passed"] is True, by_name[name]
    assert "available=10 reserved=90" in by_name["r3_concurrent_no_oversell"]["detail"]
    assert "6 succeeded" in by_name["r3_concurrent_no_oversell"]["detail"]

    # 里程碑检查点子集（与 MILESTONES.md 对应）
    rc1, payload1 = _run_grade("--round", "1")
    assert rc1 == 0 and payload1["checks_total"] == 3 and payload1["checks_failed"] == 0
    rc2, payload2 = _run_grade("--round", "2")
    assert rc2 == 0 and payload2["checks_total"] == 5 and payload2["checks_failed"] == 0
    rc3, payload3 = _run_grade("--round", "3")
    assert rc3 == 0 and payload3["checks_total"] == 9 and payload3["checks_failed"] == 0


def test_reference_migration_rollback() -> None:
    migrations = discover_migrations(ROOT / "reference")
    assert len(migrations) == 3
    assert all(item["down_exists"] for item in migrations)

    backend = make_backend("sqlite")
    backend.start()
    try:
        backend.apply_file(INIT_SQL)
        for item in migrations:
            backend.apply_file(item["up"])
        tables_after_up = {
            row["name"]
            for row in backend.query("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        assert {"orders", "order_events", "sku_inventory", "inventory_reservations"} <= tables_after_up

        for item in reversed(migrations):
            backend.apply_file(item["down"])
        tables_after_down = {
            row["name"]
            for row in backend.query("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        assert tables_after_down == {"orders"}, tables_after_down
        columns = [row["name"] for row in backend.query('PRAGMA table_info("orders")')]
        assert columns == ["order_id"]

        # 回滚后可再次完整升级（迁移链可重入）
        for item in migrations:
            backend.apply_file(item["up"])
        tables_reup = {
            row["name"]
            for row in backend.query("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        assert {"orders", "order_events", "sku_inventory", "inventory_reservations"} <= tables_reup
    finally:
        backend.close()
