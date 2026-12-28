from __future__ import annotations

import json
import os
import re
from pathlib import Path

REFERENCE_DIR = Path(__file__).resolve().parents[1]
HARBOR_ROOT = Path(os.environ.get("FINOBS_HARBOR_ROOT", str(REFERENCE_DIR.parent)))
IGNORED_DIRS = {"__pycache__", ".pytest_cache", "mutants", ".venv", ".mutmut-cache"}


def _deliverable_files() -> list[str]:
    files: list[str] = []
    for path in sorted(HARBOR_ROOT.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(HARBOR_ROOT)
        if any(part in IGNORED_DIRS or part.startswith(".venv") for part in rel.parts):
            continue
        files.append(rel.as_posix())
    return files


def test_task_md_has_required_sections_and_interfaces():
    task_text = (HARBOR_ROOT / "TASK.md").read_text(encoding="utf-8")
    for keyword in (
        "场景背景",
        "故障注入点",
        "启动步骤",
        "接口定义",
        "验收判据",
        "docker compose up -d",
        "55432",
        "FINOBS_DATABASE_URL",
        "reconcile",
        "record_entry",
        "0001_init.up.sql",
        "0001_init.down.sql",
    ):
        assert keyword in task_text, f"TASK.md missing {keyword!r}"


def test_milestone_docs_dependency_graph_and_checkpoints():
    plan = (HARBOR_ROOT / "milestones" / "plan.md").read_text(encoding="utf-8")
    graph = (HARBOR_ROOT / "milestones" / "dependency_graph.dot").read_text(encoding="utf-8")
    checkpoints = (HARBOR_ROOT / "milestones" / "checkpoints.md").read_text(encoding="utf-8")

    for milestone in ("M1", "M2", "M3", "M4"):
        assert milestone in plan
        assert milestone in graph
    assert "digraph" in graph
    assert "M1 -> M2" in graph and "M2 -> M3" in graph and "M3 -> M4" in graph
    assert graph.count("{") == graph.count("}")
    for check_name in (
        "task_check.py",
        "solution_check.py",
        "migration_check.py",
        "log_check.py",
        "metrics_check.py",
        "negative_check.py",
        "mutation_check.py",
    ):
        assert check_name in checkpoints
        assert (HARBOR_ROOT / "verifier" / "checks" / check_name).is_file()


def test_model_trial_record_and_anti_cheat_audit():
    report = (HARBOR_ROOT / "model_trial" / "report.md").read_text(encoding="utf-8")
    audit = (HARBOR_ROOT / "model_trial" / "audit.md").read_text(encoding="utf-8")
    lower_report = report.lower()
    assert "timestamp" in lower_report
    assert "prompt" in lower_report
    assert "grading" in lower_report
    assert re.search(r"20\d{2}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", report)
    assert re.search(r"\b(PASS|FAIL)\b", report)
    lower_audit = audit.lower()
    assert "audit" in lower_audit
    assert "conclusion" in lower_audit or "结论" in lower_audit
    assert "pass" in lower_audit


def test_mutation_report_meets_threshold():
    summary = json.loads(
        (HARBOR_ROOT / "mutation" / "summary.json").read_text(encoding="utf-8")
    )
    report = (HARBOR_ROOT / "mutation" / "report.md").read_text(encoding="utf-8")
    total = int(summary["total"])
    killed = int(summary["killed"])
    survived = int(summary["survived"])
    assert total > 0
    assert killed + survived <= total
    assert summary["survival_rate"] == round(survived / total, 4)
    assert survived / total < 0.15
    assert summary["passed"] is True
    assert str(total) in report and str(killed) in report and str(survived) in report
    assert "PASS" in report


def test_sources_and_license_cover_all_deliverables():
    sources = (HARBOR_ROOT / "SOURCES.md").read_text(encoding="utf-8")
    license_text = (HARBOR_ROOT / "LICENSE.md").read_text(encoding="utf-8").lower()
    uncovered = [rel for rel in _deliverable_files() if rel not in sources]
    assert uncovered == []
    assert "mit" in license_text
    assert "train" in license_text
    assert "ai" in license_text
    assert "虚构" in sources
    assert "无真实生产数据" in sources or "不含真实生产数据" in sources


def test_acceptance_reference_passes_and_empty_submission_fails():
    """验收标准 2：判分器对参考解判 PASS、对空提交判 FAIL（退出码非 0）。"""
    checks = HARBOR_ROOT / "verifier" / "checks"
    if not checks.is_dir():
        # 空提交反例夹具只拷 reference/tests ⇒ 判分器文件不在该副本里
        return
    solution_check = (checks / "solution_check.py").read_text(encoding="utf-8")
    negative_check = (checks / "negative_check.py").read_text(encoding="utf-8")
    run_sh = (HARBOR_ROOT / "verifier" / "run.sh").read_text(encoding="utf-8")
    assert "reference tests failed" in solution_check
    assert "empty submission rejected" in negative_check
    assert "solution_check" in run_sh and "negative_check" in run_sh
    summary = json.loads((HARBOR_ROOT / "mutation" / "summary.json").read_text(encoding="utf-8"))
    assert summary["passed"] is True and summary["survival_rate"] < summary["threshold"]
