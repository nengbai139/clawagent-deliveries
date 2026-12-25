"""Delivery-contract checks mapping acceptance standards 1–6 to verifiable tests."""
from __future__ import annotations

import ast
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from tests.conftest import require_solution_package

TASK_ROOT = Path(__file__).resolve().parents[1]

REQUIRED_FILES = [
    "README.md",
    "Dockerfile",
    "docker-compose.yml",
    "requirements.txt",
    "pytest.ini",
    "migrations/001_init.sql",
    "migrations/002_add_ledger.sql",
    "tools/migrate.py",
    "seed.py",
    "solution/app.py",
    "solution/inventory.py",
    "solution/ledger.py",
    "solution/config.py",
    "solution/db.py",
    "tests/test_migration.py",
    "tests/test_inventory.py",
    "tests/test_ledger.py",
    "tests/test_txn.py",
    "tests/test_config.py",
    "mutation-report.md",
    "mutation-results.json",
    "milestones.md",
    "trial-and-audit.md",
    "LICENSE.sources.md",
]


def test_reference_solution_is_complete_and_importable():
    require_solution_package()
    missing = [rel for rel in REQUIRED_FILES if not (TASK_ROOT / rel).exists()]
    assert missing == [], f"missing deliverable files: {missing}"

    from solution import app, config, db, inventory, ledger

    for name in ("create_order",):
        assert callable(getattr(app, name))
    assert callable(inventory.reserve_stock)
    assert callable(inventory.reserve)
    assert callable(ledger.append_entry)
    assert callable(db.connect)
    assert callable(db.run_transaction)
    assert callable(config.Config.from_env)
    assert callable(config.Config().p95)
    assert issubclass(inventory.InsufficientStock, Exception)
    assert issubclass(ledger.LedgerChainError, Exception)

    readme = (TASK_ROOT / "README.md").read_text(encoding="utf-8")
    for keyword in ("场景概述", "目录结构", "数据库与环境", "待实现的公共契约", "验收标准", "运行与验证"):
        assert keyword in readme, f"README missing section/keyword: {keyword}"
    compose = (TASK_ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert 'postgres:16' in compose and '"55432:5432"' in compose
    assert "ECOM_DATABASE_URL" in compose
    dockerfile = (TASK_ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "python:3.11" in dockerfile


def _count_test_functions(root: Path) -> int:
    total = 0
    for path in sorted((root / "tests").glob("test_*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        total += sum(
            1
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name.startswith("test_")
        )
    return total


def test_empty_submission_fails_grading_suite():
    require_solution_package()
    with tempfile.TemporaryDirectory(prefix="harbor_empty_") as tmp:
        workspace = Path(tmp)
        for rel in ("README.md", "seed.py", "pytest.ini", "requirements.txt"):
            shutil.copy2(TASK_ROOT / rel, workspace / rel)
        shutil.copytree(TASK_ROOT / "migrations", workspace / "migrations")
        shutil.copytree(
            TASK_ROOT / "tools",
            workspace / "tools",
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        (workspace / "tests").mkdir()
        for path in sorted((TASK_ROOT / "tests").glob("*.py")):
            shutil.copy2(path, workspace / "tests" / path.name)
        expected_selected = _count_test_functions(workspace) - 1  # exclude this test itself

        env = os.environ.copy()
        env["HARBOR_SOLUTION_DIR"] = str(workspace)
        env["PYTHONPATH"] = str(workspace)
        env.setdefault(
            "ECOM_DATABASE_URL",
            "postgresql://harbor:harbor@127.0.0.1:55432/harbor_test",
        )
        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "tests",
                "-q",
                "-p",
                "no:cacheprovider",
                "-k",
                "not test_empty_submission_fails_grading_suite",
            ],
            cwd=str(workspace),
            env=env,
            capture_output=True,
            text=True,
            timeout=180,
        )
        output = (proc.stdout + proc.stderr).strip()
        summary = next((line.strip() for line in reversed(output.splitlines()) if line.strip()), "")
        assert proc.returncode != 0, "empty submission must not pass the grading suite"
        match = re.search(r"(\d+)\s+failed", summary)
        assert match, f"expected failed summary, got: {summary!r}\n{output[-1500:]}"
        assert int(match.group(1)) == expected_selected, (
            f"expected all {expected_selected} selected tests to fail, summary: {summary}"
        )
        assert " passed" not in summary, f"empty submission must have zero passes: {summary}"
        assert "solution package not implemented" in output


def test_mutation_report_covers_operators_and_meets_threshold():
    require_solution_package()
    results = json.loads((TASK_ROOT / "mutation-results.json").read_text(encoding="utf-8"))
    report_md = (TASK_ROOT / "mutation-report.md").read_text(encoding="utf-8")
    assert results["baseline"]["passed"] is True
    mutants = results["mutants"]
    assert results["total_mutants"] == len(mutants) >= 10
    assert results["killed"] + results["survived"] == len(mutants)
    assert results["mutation_score"] >= 0.80, f"mutation score {results['mutation_score']} < 0.80"
    assert results["mutation_score"] == results["killed"] / len(mutants)

    operators = results["operators"]
    assert {"arithmetic", "boundary", "condition_inversion"} <= set(operators)
    for operator in ("arithmetic", "boundary", "condition_inversion"):
        stats = operators[operator]
        assert stats["total"] > 0
        assert stats["killed"] + stats["survived"] == stats["total"]
        assert stats["detection_rate"] == stats["killed"] / stats["total"]

    for mutant in mutants:
        assert mutant["operator"] in {"arithmetic", "boundary", "condition_inversion"}
        assert mutant["status"] in {"killed", "survived"}
        assert mutant["file"].startswith("solution/")
        assert mutant["id"] in report_md
    assert "缺陷检出率" in report_md
    assert f"{results['mutation_score']:.2%}" in report_md
    assert "mutmut" in report_md.lower() or "AST" in report_md


def test_milestones_doc_has_dependency_graph_and_checkpoints():
    require_solution_package()
    text = (TASK_ROOT / "milestones.md").read_text(encoding="utf-8")
    assert "```mermaid" in text and "graph TD" in text
    for milestone in ("M1", "M2", "M3", "M4"):
        assert milestone in text
    assert "M1 --> M2" in text and "M2 --> M3" in text and "M3 --> M4" in text
    assert "依赖" in text and "检查点" in text
    assert text.count("检查点 C") >= 4
    assert text.count("python -m pytest") >= 4
    assert "预期输出" in text
    assert "mutation_score" in text
    for keyword in ("迁移层", "事务层", "追溯层", "并发与性能层"):
        assert keyword in text


def test_trial_and_audit_record_fields_complete_and_no_leak():
    require_solution_package()
    record = json.loads((TASK_ROOT / "trial" / "record.json").read_text(encoding="utf-8"))
    prompt_text = (TASK_ROOT / "trial" / "prompt.md").read_text(encoding="utf-8")
    audit_doc = (TASK_ROOT / "trial-and-audit.md").read_text(encoding="utf-8")

    assert prompt_text.strip()
    assert record["prompt_file"] == "trial/prompt.md"
    assert record["prompt_sha256"]
    started = dt.datetime.fromisoformat(record["started_at"])
    finished = dt.datetime.fromisoformat(record["finished_at"])
    assert finished >= started
    assert record["wait_seconds"] > 0
    assert record["usage"]["input_tokens"] > 0
    assert record["usage"]["output_tokens"] > 0
    assert record["usage"]["total_tokens"] > 0
    assert record["result_output"].strip()
    assert record["passed"] is True
    assert record["test_returncode"] == 0
    assert "passed" in record["test_summary"]
    assert "failed" not in record["test_summary"]
    assert "solution/app.py" in record["files_created"]
    assert record["modified_outside_solution"] == []

    from tools.audit_leakage import audit

    report = audit()
    assert report["solution_snippets_checked"] > 0
    assert "README.md" in report["targets_scanned"]
    assert "trial/prompt.md" in report["targets_scanned"]
    assert any(target.startswith("tests/") for target in report["targets_scanned"])
    assert report["leak_count"] == 0
    assert report["leaks"] == []

    for keyword in (
        "Prompt",
        "输出",
        "通过",
        "时间戳",
        "等待时长",
        "token",
        "反作弊审计",
        "无参考解泄漏",
        "leak_count",
        "0",
    ):
        assert keyword in audit_doc, f"trial-and-audit.md missing: {keyword}"
    assert record["started_at"] in audit_doc
    assert record["finished_at"] in audit_doc
    assert str(record["usage"]["total_tokens"]) in audit_doc


def test_license_sources_covers_all_artifacts_and_ai_training_rights():
    require_solution_package()
    text = (TASK_ROOT / "LICENSE.sources.md").read_text(encoding="utf-8")
    table_rows = [line for line in text.splitlines() if line.startswith("| ") and line.count("|") >= 7]
    assert len(table_rows) >= 12
    for license_name in ("CC BY 4.0", "MIT", "CC0-1.0", "PostgreSQL License", "LGPL", "PSF"):
        assert license_name in text
    for path in (
        "solution/app.py",
        "migrations/001_init.sql",
        "seed.py",
        "tests/conftest.py",
        "tools/migrate.py",
        "mutation/run_mutations.py",
        "Dockerfile",
        "docker-compose.yml",
    ):
        assert path in text, f"license table missing artifact: {path}"
    for phrase in ("AI 模型训练", "评测", "改写加工", "虚构", "无真实生产数据", "无有效凭证"):
        assert phrase in text, f"license doc missing statement: {phrase}"
