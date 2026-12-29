"""订单 17004 六条验收标准的交付物自检（pytest）。"""

from __future__ import annotations

import ast
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import psycopg2
import yaml

B4_ROOT = Path(__file__).resolve().parent.parent
if str(B4_ROOT) not in sys.path:
    sys.path.insert(0, str(B4_ROOT))
if str(B4_ROOT / "workspace") not in sys.path:
    sys.path.insert(0, str(B4_ROOT / "workspace"))

import config  # noqa: E402
from scripts.pg_local import ensure_cluster  # noqa: E402
from verifier.run import (  # noqa: E402
    create_fresh_database,
    drop_database,
    load_module,
    prepare_workspace,
    run_baseline,
)


def _load_script(relative_path: str, module_name: str):
    path = B4_ROOT / relative_path
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ImportError(str(path))
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


def test_env_reproducible():
    required = [
        "TASK.md",
        "requirements.txt",
        "docker-compose.yml",
        "Dockerfile",
        "workspace/schema.sql",
        "workspace/config.py",
        "workspace/db.py",
        "workspace/ledger_service.py",
        "workspace/settlement.py",
        "workspace/migrations/V1__init_schema.sql",
        "workspace/migrations/V1__init_schema.down.sql",
        "workspace/migrations/V2__seed_data.sql",
        "workspace/migrations/V2__seed_data.down.sql",
        "workspace/migrations/V3__settlement_integrity.sql",
        "workspace/migrations/V4__reconcile_view.sql",
        "workspace/migrations/V4__reconcile_view.down.sql",
        "reference_solution/ledger_service.py",
        "reference_solution/migrations/V3__fix_settlement.sql",
        "reference_solution/migrations/V3__fix_settlement.down.sql",
        "verifier/run.py",
        "tests/test_acceptance.py",
        "tests/test_service_units.py",
        "test/mutation_test.py",
        "scripts/anti_cheat_audit.py",
        "scripts/config_scan.py",
        "AUDIT.md",
        "SOURCES.md",
        "LICENSE.md",
    ]
    missing = [rel for rel in required if not (B4_ROOT / rel).is_file() or (B4_ROOT / rel).stat().st_size == 0]
    assert missing == [], f"missing deliverables: {missing}"

    pinned = [
        line.strip()
        for line in (B4_ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    assert pinned and all("==" in line for line in pinned), pinned

    compose = yaml.safe_load((B4_ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    pg_service = compose["services"]["postgres"]
    assert pg_service["image"] == "postgres:16-alpine"
    assert any("55442" in str(port) and ":5432" in str(port) for port in pg_service["ports"])
    assert pg_service["environment"]["POSTGRES_DB"] == "${B4_PG_DB:-finance_diag}"

    task_text = (B4_ROOT / "TASK.md").read_text(encoding="utf-8")
    for token in ("慢查询", "行锁竞争", "事务半提交", "迁移失败", "docker compose up -d", "pg_local.py ensure"):
        assert token in task_text, token

    config_text = (B4_ROOT / "workspace" / "config.py").read_text(encoding="utf-8")
    ast.parse(config_text)

    # 空库上参考解迁移链 up -> down -> up 可稳定复现
    ensure_cluster()
    settings = config.load_settings()
    workspace_dir = prepare_workspace("reference")
    dbname, url = create_fresh_database(settings, "acc1")
    conn = None
    try:
        conn = psycopg2.connect(url)
        db_module = load_module(workspace_dir, "db")
        migrations = workspace_dir / "migrations"
        assert db_module.apply_migrations(conn, migrations, "up") == ["V1", "V2", "V3", "V4"]
        assert db_module.business_tables(conn) == [
            "account_balance",
            "ledger_entry",
            "settlement_batch",
            "settlement_repair_log",
        ]
        assert sorted(db_module.apply_migrations(conn, migrations, "down")) == ["V1", "V2", "V3", "V4"]
        assert db_module.business_tables(conn) == []
        assert db_module.apply_migrations(conn, migrations, "up") == ["V1", "V2", "V3", "V4"]
    finally:
        if conn is not None:
            conn.close()
        drop_database(settings, dbname)
        shutil.rmtree(workspace_dir.parent, ignore_errors=True)

    scan_module = _load_script("scripts/config_scan.py", "b4_config_scan_for_test")
    scan = scan_module.scan()
    assert scan["ok"] is True and scan["violations"] == [], scan


def test_empty_reference_baseline():
    ensure_cluster()
    empty = run_baseline("empty")
    reference = run_baseline("reference")
    assert empty["total_score"] == 0, empty
    assert empty["all_checks_passed"] is False
    assert all(not item["passed"] for item in empty["checks"]), empty["checks"]
    assert reference["total_score"] == 100, reference
    assert reference["all_checks_passed"] is True
    assert all(item["passed"] for item in reference["checks"]), reference["checks"]
    assert sum(item["weight"] for item in reference["checks"]) == 100
    slow = next(item for item in reference["checks"] if item["name"] == "slow_query")
    lock = next(item for item in reference["checks"] if item["name"] == "lock_contention")
    assert slow["details"]["p95_ms"] <= slow["details"]["threshold_ms"]
    assert lock["details"]["errors"] == 0 and lock["details"]["attempts"] == 20 * 10


def test_mutation_score():
    ensure_cluster()
    proc = subprocess.run(
        [sys.executable, "test/mutation_test.py"],
        cwd=str(B4_ROOT),
        text=True,
        capture_output=True,
        timeout=240,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    summary = json.loads(proc.stdout)
    assert summary["total"] >= 6
    assert summary["killed"] / summary["total"] * 100 >= 80
    assert summary["kill_rate_percent"] >= summary["threshold_percent"]
    assert summary["baseline_tests_passed"] is True
    report = (B4_ROOT / "mutation_report.txt").read_text(encoding="utf-8")
    assert f"total={summary['total']} killed={summary['killed']}" in report
    assert "kill_rate=" in report and "passed=True" in report
    for mutant in summary["mutants"]:
        assert mutant["id"] in report
        assert mutant["status"] in ("killed", "survived")
        assert mutant["operator"] in (
            "arithmetic_reversal",
            "delete_statement",
            "return_replacement",
            "condition_negation",
        )


def test_milestone_dependency_graph():
    text = (B4_ROOT / "TASK.md").read_text(encoding="utf-8")
    for milestone in ("M1", "M2", "M3", "M4"):
        assert milestone in text
    assert "M1 建库与种子数据" in text
    assert "M2 故障注入与参考解" in text
    assert "M3 判分器与变异测试" in text
    assert "M4 模型试做与反作弊审计" in text
    graph_match = re.search(r"```text\n(.*?)```", text, re.S)
    assert graph_match, "missing dependency graph code block"
    graph = graph_match.group(1)
    for arrow in ("M1", "M2", "M3", "M4", "──>", "├──>", "└──>"):
        assert arrow in graph
    assert "建库" in graph and "故障注入" in graph and "判分" in graph and "审计" in graph
    assert "检查点命令" in text and "通过标准" in text
    assert "实测结果" in text
    assert "时间戳" in text and "token 记录" in text
    assert "input_tokens=151" in text and "output_tokens=4449" in text
    assert "2026-12-29T10:32:28+08:00" in text


def test_model_trial_audit():
    audit_text = (B4_ROOT / "AUDIT.md").read_text(encoding="utf-8")
    assert "模型试做" in audit_text and "反作弊" in audit_text
    assert "deepseek-flash" in audit_text
    assert "input_tokens" in audit_text and "output_tokens" in audit_text
    assert "timestamp" in audit_text or "时间戳" in audit_text
    assert "7/7" in audit_text
    assert "findings=[]" in audit_text or "findings: []" in audit_text

    raw = json.loads((B4_ROOT / "audit" / "ai_trial_raw.json").read_text(encoding="utf-8"))
    assert raw["trial"]["mode"] == "live_llm_api"
    assert raw["trial"]["usage"]["input_tokens"] > 0
    assert raw["trial"]["usage"]["output_tokens"] > 0
    assert raw["evaluation"]["matched"] is True
    assert raw["evaluation"]["matched_fields"] == raw["evaluation"]["expected_fields"] == 7
    assert raw["snapshot"]["duplicate_batch_references"]
    assert raw["snapshot"]["incomplete_batches"]
    assert raw["snapshot"]["balance_drift"]
    assert raw["snapshot"]["migration_failure"]["error"]

    audit_module = _load_script("scripts/anti_cheat_audit.py", "b4_anti_cheat_for_test")
    report = audit_module.run_audit()
    assert report["passed"] is True, report
    assert report["findings"] == []
    assert report["checks_total"] >= 8
    stored = json.loads((B4_ROOT / "audit" / "anti_cheat_report.json").read_text(encoding="utf-8"))
    assert stored["passed"] is True and stored["checks_failed"] == 0


def test_source_license():
    sources = (B4_ROOT / "SOURCES.md").read_text(encoding="utf-8")
    license_text = (B4_ROOT / "LICENSE.md").read_text(encoding="utf-8")
    for dep in ("Python", "PostgreSQL", "psycopg2-binary", "pytest", "pytest-timeout", "PyYAML"):
        assert dep in sources, dep
    for version in ("2.9.10", "9.2.0", "2.4.0", "6.0.5"):
        assert version in sources, version
    for license_token in ("PSF", "PostgreSQL License", "LGPL-3.0", "MIT", "Apache-2.0"):
        assert license_token in sources, license_token
    assert "训练" in sources and "改写" in sources
    assert "虚构" in sources and "无真实" in sources.replace(" ", "") or "不含真实" in sources
    assert "MIT License" in license_text
    assert "Copyright" in license_text
    assert "原创" in license_text
    assert "虚构" in license_text
