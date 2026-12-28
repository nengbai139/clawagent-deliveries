"""交付物验收标准测试：逐条对应任务要求的 6 条验收标准。"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

REQUIRED_FILES = [
    "TASK.md",
    "SOURCES.md",
    "LICENSE.md",
    "AUDIT.md",
    "requirements.txt",
    "docker-compose.yml",
    "workspace/schema.sql",
    "workspace/migrations/V1__init.sql",
    "workspace/migrations/V2__add_balance_index.sql",
    "workspace/src/db.py",
    "workspace/src/models.py",
    "workspace/src/ledger_service.py",
    "workspace/src/balance_service.py",
    "workspace/src/cache.py",
    "reference_solution/migrations/V2__add_balance_index.sql",
    "reference_solution/src/db.py",
    "reference_solution/src/ledger_service.py",
    "reference_solution/src/balance_service.py",
    "reference_solution/src/cache.py",
    "verifier/run.py",
    "verifier/checks.py",
    "test/migration_test.py",
    "test/cache_test.py",
    "test/concurrency_test.py",
    "test/perf_test.py",
    "test/mutation_test.py",
    "test/deliverable_test.py",
    "audit/model_trial_log.json",
    "audit/model_trial_output.md",
]


def test_deliverable_standard1_harbor_task_environment_complete():
    missing = []
    for rel in REQUIRED_FILES:
        path = ROOT / rel
        if not path.is_file() or path.stat().st_size == 0:
            missing.append(rel)
    assert missing == [], f"missing or empty deliverable files: {missing}"

    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "5432:5432" in compose, "docker-compose must expose PostgreSQL on 5432"
    helpers = (ROOT / "test" / "helpers.py").read_text(encoding="utf-8")
    assert 'os.environ.get("PGPORT", "5432")' in helpers
    assert 'os.environ.get("PGUSER", "finance")' in helpers
    assert "CREATE DATABASE" in helpers  # fresh temporary database per test

    task = (ROOT / "TASK.md").read_text(encoding="utf-8")
    for keyword in ("docker compose up -d", "FIN_DB_DSN", "pytest test/", "verifier/run.py"):
        assert keyword in task, f"TASK.md missing reproducible command/keyword: {keyword}"

    sys.path.insert(0, str(ROOT / "verifier"))
    import checks as verifier_checks  # noqa: E402

    assert len(verifier_checks.CHECKS) == 21
    assert sum(check["weight"] for check in verifier_checks.CHECKS) == 100.0


def _run_verifier(target: str) -> dict:
    with tempfile.TemporaryDirectory(prefix="fin_deliverable_") as tmp:
        out = Path(tmp) / "result.json"
        proc = subprocess.run(
            [
                sys.executable,
                str(ROOT / "verifier" / "run.py"),
                "--target",
                target,
                "--json-out",
                str(out),
            ],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=600,
        )
        assert proc.returncode == 0, proc.stderr[-2000:]
        return json.loads(out.read_text(encoding="utf-8"))


def test_deliverable_standard2_reference_passes_and_empty_submission_scores_zero():
    empty = _run_verifier("workspace")
    assert empty["score"] == 0.0
    assert empty["passed"] == 0
    assert empty["total"] == 21

    reference = _run_verifier("reference_solution")
    assert reference["score"] == 100.0
    assert reference["passed"] == reference["total"] == 21


def test_deliverable_standard3_mutation_results_attached():
    report = (ROOT / "mutation_report.txt").read_text(encoding="utf-8")
    assert "generated_at_utc=" in report
    assert report.count("status=KILLED") == 6
    assert report.count("status=SURVIVED") == 0
    assert "kill_rate=1.0000" in report
    for category in ("arithmetic", "boolean", "statement_deletion", "index_deletion"):
        assert f"category={category}" in report


def test_deliverable_standard4_milestones_dependency_graph_and_checkpoints():
    task = (ROOT / "TASK.md").read_text(encoding="utf-8")
    for milestone in ("M1", "M2", "M3", "M4"):
        assert milestone in task
    for duration in ("0.5 天", "1.6 天", "1.2 天", "0.8 天"):
        assert duration in task
    assert "检查点" in task
    assert "依赖图" in task
    assert "──▶" in task and "▶" in task
    assert "并行" in task
    assert "workspace ──▶ reference_solution ──▶ verifier ──▶ audit" in task


def test_deliverable_standard5_model_trial_and_anti_cheat_audit_recorded():
    log = json.loads(
        (ROOT / "audit" / "model_trial_log.json").read_text(encoding="utf-8")
    )
    assert log["model"]
    for step in ("step1", "step2"):
        record = log[step]
        assert record["start_utc"] and record["end_utc"]
        assert record["duration_seconds"] > 0
        assert record["usage"]["input_tokens"] > 0
        assert record["usage"]["output_tokens"] > 0
    assert log["reference_overlap"]["max_contiguous_token_overlap_ratio"] < 0.2

    audit_md = (ROOT / "AUDIT.md").read_text(encoding="utf-8")
    for keyword in (
        "开始（UTC）",
        "等待/耗时",
        "input_tokens",
        "output_tokens",
        "反作弊",
        "0.76%",
    ):
        assert keyword in audit_md, f"AUDIT.md missing {keyword!r}"

    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "anti_cheat_audit.py")],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 0, proc.stderr
    result = json.loads(proc.stdout)
    assert result["audit_passed"] is True
    assert result["finding_count"] == 0


def test_deliverable_standard6_sources_and_license_cover_all_files():
    sources = (ROOT / "SOURCES.md").read_text(encoding="utf-8")
    deliverable_files = []
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT).as_posix()
        if "__pycache__" in rel or rel.startswith(".pytest_cache"):
            continue
        deliverable_files.append(rel)
    assert deliverable_files
    missing = [rel for rel in deliverable_files if f"`{rel}`" not in sources]
    assert missing == [], f"files missing from SOURCES.md: {missing}"

    license_text = (ROOT / "LICENSE.md").read_text(encoding="utf-8")
    assert "MIT License" in license_text
    assert "修改" in license_text and "训练" in license_text and "评测" in license_text
    assert "虚构数据" in license_text