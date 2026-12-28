"""验收标准 2（前半）：空提交必须被判定为失败。"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_empty_submission_fails() -> None:
    completed = subprocess.run(
        [
            sys.executable,
            str(ROOT / "grader/grade.py"),
            "--empty",
            "--backend",
            "sqlite",
            "--json",
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert completed.returncode == 1, (
        f"empty submission must exit 1, got {completed.returncode}; "
        f"stdout={completed.stdout} stderr={completed.stderr}"
    )
    payload = json.loads(completed.stdout)
    assert payload["target"] == "empty"
    assert payload["passed"] is False
    assert payload["checks_total"] >= 8
    assert payload["checks_failed"] == payload["checks_total"]
    assert payload["checks_passed"] == 0
    failed_names = {item["name"] for item in payload["checks"] if not item["passed"]}
    for required in (
        "r1_migrations_present",
        "r1_schema_orders",
        "r1_order_lifecycle",
        "r2_schema_order_events",
        "r2_audit_events",
        "r3_schema_inventory",
        "r3_inventory_lifecycle",
    ):
        assert required in failed_names, f"empty submission unexpectedly passed {required}"
