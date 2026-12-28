"""Contract tests for the grader: environment wiring, target isolation, audit."""
from __future__ import annotations

import ast
import os
import sys
from pathlib import Path

HARBOR_ROOT = Path(__file__).resolve().parents[1]
if str(HARBOR_ROOT) not in sys.path:
    sys.path.insert(0, str(HARBOR_ROOT))

from grader import config  # noqa: E402
from grader.checks.anti_cheat_check import audit_grader  # noqa: E402
from grader.run import resolve_runtime_dir  # noqa: E402


def test_thresholds_come_from_env(monkeypatch):
    monkeypatch.setenv("HARBOR_P95_MS_LIMIT", "123")
    monkeypatch.setenv("HARBOR_RPS_MIN", "456")
    monkeypatch.setenv("HARBOR_ERROR_RATE_MAX_PCT", "0.5")
    monkeypatch.setenv("HARBOR_ROUNDS", "5")
    thresholds = config.thresholds_from_env()
    assert thresholds.p95_ms_limit == 123.0
    assert thresholds.rps_min == 456.0
    assert thresholds.error_rate_max_pct == 0.5


def test_default_thresholds_match_task_md(monkeypatch):
    for name in (
        "HARBOR_P95_MS_LIMIT",
        "HARBOR_RPS_MIN",
        "HARBOR_ERROR_RATE_MAX_PCT",
        "HARBOR_ROUNDS",
    ):
        monkeypatch.delenv(name, raising=False)
    thresholds = config.thresholds_from_env()
    assert thresholds.p95_ms_limit == 500.0
    assert thresholds.rps_min == 800.0
    assert thresholds.error_rate_max_pct == 0.1
    assert thresholds.rounds == 5


def test_empty_target_does_not_overlay_reference(tmp_path):
    runtime = resolve_runtime_dir(HARBOR_ROOT, "empty", tmp_path / "empty")
    workspace_order = (HARBOR_ROOT / "workspace" / "src" / "api" / "order.py").read_text(encoding="utf-8")
    copied_order = (runtime / "src" / "api" / "order.py").read_text(encoding="utf-8")
    assert copied_order == workspace_order
    ref_order = (HARBOR_ROOT / "reference_solution" / "src" / "api" / "order.py").read_text(encoding="utf-8")
    assert copied_order != ref_order
    assert "redis" not in copied_order


def test_reference_target_overlays_only_changed_files(tmp_path):
    runtime = resolve_runtime_dir(HARBOR_ROOT, "reference_solution", tmp_path / "ref")
    ref_order = (HARBOR_ROOT / "reference_solution" / "src" / "api" / "order.py").read_text(encoding="utf-8")
    assert (runtime / "src" / "api" / "order.py").read_text(encoding="utf-8") == ref_order
    assert (runtime / "src" / "schemas.py").is_file()
    assert (runtime / "src" / "main.py").is_file()


def test_reference_uses_cache_bulk_and_pool():
    ref_order = (HARBOR_ROOT / "reference_solution" / "src" / "api" / "order.py").read_text(encoding="utf-8")
    ref_db = (HARBOR_ROOT / "reference_solution" / "src" / "db.py").read_text(encoding="utf-8")
    assert "raw.eval(_DECREMENT_LUA" in ref_order and "HINCRBY" in ref_order
    assert "execute_values(" in ref_order and "_INSERT_ITEMS_SQL" in ref_order
    assert "ORDER BY product_id" in ref_order and "ANY(%s::bigint[])" in ref_order
    assert 'get_int_env("DB_POOL_SIZE", 20)' in ref_db


def test_workspace_baseline_is_not_tuned():
    ws_order = (HARBOR_ROOT / "workspace" / "src" / "api" / "order.py").read_text(encoding="utf-8")
    ws_db = (HARBOR_ROOT / "workspace" / "src" / "db.py").read_text(encoding="utf-8")
    tree = ast.parse(ws_order)
    assert tree is not None
    assert "Redis" not in ws_order and "HINCRBY" not in ws_order
    assert 'get_int_env("DB_POOL_SIZE", 5)' in ws_db


def test_anti_cheat_audit_passes():
    result = audit_grader(HARBOR_ROOT)
    assert result["passed"] is True, result["findings"]
    assert result["findings"] == []
