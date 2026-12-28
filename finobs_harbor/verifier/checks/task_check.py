#!/usr/bin/env python3
"""检查 Harbor 任务环境交付物是否齐全（对应验收标准 1、4、5、6 的结构部分）。"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import ROOT, fail, pass_  # noqa: E402

REQUIRED_FILES = [
    "TASK.md",
    "env/docker-compose.yml",
    "env/init.sql",
    "env/seed.py",
    "env/app/main.py",
    "env/app/ledger_svc.py",
    "reference/app/ledger_svc.py",
    "reference/app/observe.py",
    "reference/migrations/0001_init.up.sql",
    "reference/migrations/0001_init.down.sql",
    "reference/tests/test_reconciliation.py",
    "reference/tests/test_concurrency.py",
    "reference/tests/test_observe_log.py",
    "reference/tests/test_observe_metrics.py",
    "reference/tests/test_migration.py",
    "verifier/run.sh",
    "verifier/checks/task_check.py",
    "verifier/checks/solution_check.py",
    "verifier/checks/migration_check.py",
    "verifier/checks/log_check.py",
    "verifier/checks/metrics_check.py",
    "verifier/checks/mutation_check.py",
    "verifier/checks/negative_check.py",
    "mutation/report.md",
    "mutation/summary.json",
    "model_trial/report.md",
    "model_trial/audit.md",
    "milestones/plan.md",
    "milestones/dependency_graph.dot",
    "milestones/checkpoints.md",
    "SOURCES.md",
    "LICENSE.md",
]

TASK_KEYWORDS = [
    "场景背景",
    "故障注入点",
    "启动步骤",
    "接口定义",
    "验收判据",
    "docker compose up -d",
    "FINOBS_DATABASE_URL",
    "reconcile",
    "record_entry",
    "observe",
    "0001_init.up.sql",
    "0001_init.down.sql",
]

VERIFIER_CHECK_NAMES = [
    "task_check.py",
    "solution_check.py",
    "migration_check.py",
    "log_check.py",
    "metrics_check.py",
    "negative_check.py",
    "mutation_check.py",
]

IGNORED_DIRS = {
    "__pycache__",
    ".pytest_cache",
    "mutants",
    ".venv",
    ".mutmut-cache",
}


def _deliverable_files() -> list[str]:
    files: list[str] = []
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT)
        if any(part in IGNORED_DIRS or part.startswith(".venv") for part in rel.parts):
            continue
        files.append(rel.as_posix())
    return files


def main() -> int:
    problems: list[str] = []

    missing = [name for name in REQUIRED_FILES if not (ROOT / name).is_file()]
    if missing:
        problems.append(f"missing deliverable files: {missing}")

    task_path = ROOT / "TASK.md"
    if task_path.is_file():
        task_text = task_path.read_text(encoding="utf-8")
        absent = [keyword for keyword in TASK_KEYWORDS if keyword not in task_text]
        if absent:
            problems.append(f"TASK.md missing keywords: {absent}")

    checkpoints = ROOT / "milestones" / "checkpoints.md"
    if checkpoints.is_file():
        checkpoint_text = checkpoints.read_text(encoding="utf-8")
        absent_checks = [name for name in VERIFIER_CHECK_NAMES if name not in checkpoint_text]
        if absent_checks:
            problems.append(f"checkpoints.md does not map verifier checks: {absent_checks}")

    graph = ROOT / "milestones" / "dependency_graph.dot"
    if graph.is_file():
        graph_text = graph.read_text(encoding="utf-8")
        if "digraph" not in graph_text or "->" not in graph_text:
            problems.append("dependency_graph.dot is not a digraph with edges")
        for milestone in ("M1", "M2", "M3", "M4"):
            if milestone not in graph_text:
                problems.append(f"dependency_graph.dot missing node {milestone}")
        if graph_text.count("{") != graph_text.count("}"):
            problems.append("dependency_graph.dot has unbalanced braces")

    sources = ROOT / "SOURCES.md"
    if sources.is_file():
        sources_text = sources.read_text(encoding="utf-8")
        uncovered = [rel for rel in _deliverable_files() if rel not in sources_text]
        if uncovered:
            problems.append(f"SOURCES.md does not cover files: {uncovered}")

    license_file = ROOT / "LICENSE.md"
    if license_file.is_file():
        license_text = license_file.read_text(encoding="utf-8").lower()
        if "train" not in license_text or "mit" not in license_text:
            problems.append("LICENSE.md missing training authorization or license summary")

    trial = ROOT / "model_trial" / "report.md"
    if trial.is_file():
        trial_text = trial.read_text(encoding="utf-8").lower()
        for keyword in ("timestamp", "prompt", "grading"):
            if keyword not in trial_text:
                problems.append(f"model_trial/report.md missing {keyword}")
    audit = ROOT / "model_trial" / "audit.md"
    if audit.is_file():
        audit_text = audit.read_text(encoding="utf-8").lower()
        if "conclusion" not in audit_text and "结论" not in audit_text:
            problems.append("model_trial/audit.md missing conclusion")

    if problems:
        for problem in problems:
            print(f"  - {problem}", flush=True)
        return fail("task_check: deliverable structure incomplete")

    return pass_(
        f"task_check: {len(REQUIRED_FILES)} required paths present, TASK sections complete, "
        f"milestones/checkpoints/sources cross-checked ({len(_deliverable_files())} files)"
    )


if __name__ == "__main__":
    raise SystemExit(main())
