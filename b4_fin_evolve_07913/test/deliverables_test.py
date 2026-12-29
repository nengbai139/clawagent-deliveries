from __future__ import annotations

import ast
import json
import re
import shutil
from pathlib import Path

from conftest import PACKAGE_ROOT, checks
from verifier import scoring

IGNORED_PARTS = {"__pycache__", ".pytest_cache", ".venv", ".mutmut-cache"}


def _deliverable_files() -> list[str]:
    files: list[str] = []
    for path in sorted(PACKAGE_ROOT.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(PACKAGE_ROOT)
        if any(part in IGNORED_PARTS or part.startswith(".venv") for part in rel.parts):
            continue
        if path.suffix in {".pyc", ".pyo"}:
            continue
        files.append(rel.as_posix())
    return files


def test_task_md_has_harbor_sections_commands_and_interfaces():
    text = (PACKAGE_ROOT / "TASK.md").read_text(encoding="utf-8")
    required = [
        "财务中台",
        "跨模块功能演进",
        "ledger_entry",
        "account_balance",
        "journal_line",
        "V1__init.sql",
        "V2__add_balance_constraint.sql",
        "post_entry",
        "SELECT ... FOR UPDATE",
        "docker compose up -d",
        "55434",
        "B4FIN_DATABASE_URL",
        "PostgreSQL 14",
        "postgres:14-alpine",
        "pytest test/migration_test.py test/concurrency_test.py -v",
        "pytest test/mutation_test.py -v",
        "pytest verifier/run.py -v",
        "空提交",
        "参考解",
        "PostingConflict",
        "里程碑",
        "依赖图",
        "检查点",
        "M1",
        "M2",
        "M3",
        "M4",
        "workspace -> reference_solution -> verifier -> audit",
    ]
    missing = [keyword for keyword in required if keyword not in text]
    assert missing == [], f"TASK.md 缺少：{missing}"


def test_milestone_plan_dependency_graph_and_checkpoints():
    plan = (PACKAGE_ROOT / "milestones" / "plan.md").read_text(encoding="utf-8")
    graph = (PACKAGE_ROOT / "milestones" / "dependency_graph.txt").read_text(
        encoding="utf-8"
    )
    checkpoints = (PACKAGE_ROOT / "milestones" / "checkpoints.md").read_text(
        encoding="utf-8"
    )
    for milestone in ("M1", "M2", "M3", "M4"):
        assert milestone in plan, milestone
        assert milestone in checkpoints, milestone
    assert "workspace -> reference_solution -> verifier -> audit" in graph
    assert "reference_solution -> verifier" in graph
    assert "verifier -> audit" in graph
    assert "M1" in graph and "M2" in graph and "M3" in graph and "M4" in graph
    assert "检查点" in checkpoints


def test_audit_records_model_trial_timestamps_waits_tokens_overlap_and_anti_cheat():
    audit = (PACKAGE_ROOT / "AUDIT.md").read_text(encoding="utf-8")
    lower = audit.lower()
    assert re.search(r"20\d{2}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", audit)
    for keyword in (
        "模型试做",
        "时间戳",
        "等待时长",
        "token",
        "重合率",
        "反作弊",
        "PASS",
        "未泄漏",
        "reference_solution",
    ):
        assert keyword.lower() in lower, f"AUDIT.md 缺少 {keyword}"
    assert re.search(r"tokens?\s*[=:：]\s*\d", lower) or re.search(r"\d+\s*tokens", lower)
    assert "%" in audit
    assert "ms" in audit or "s" in lower


def test_sources_and_license_cover_all_deliverables():
    sources = (PACKAGE_ROOT / "SOURCES.md").read_text(encoding="utf-8")
    license_text = (PACKAGE_ROOT / "LICENSE.md").read_text(encoding="utf-8").lower()
    uncovered = [rel for rel in _deliverable_files() if rel not in sources]
    assert uncovered == [], f"SOURCES.md 未覆盖：{uncovered}"
    for keyword in ("虚构", "无真实生产数据"):
        assert keyword in sources
    for keyword in ("mit", "train", "evaluation", "modify", "改写"):
        assert keyword in license_text or keyword in (PACKAGE_ROOT / "LICENSE.md").read_text(
            encoding="utf-8"
        ).lower()


def test_mutation_report_summary_and_trial_candidate_exist():
    summary = json.loads((PACKAGE_ROOT / "reports" / "mutation_report.json").read_text(encoding="utf-8"))
    assert summary["passed"] is True
    assert summary["kill_rate"] >= summary["threshold"] >= 0.8
    reference = (
        PACKAGE_ROOT / "reference_solution" / "src" / "ledger_service.py"
    ).read_text(encoding="utf-8")
    trial = (
        PACKAGE_ROOT / "model_trial" / "trial_candidate" / "src" / "ledger_service.py"
    ).read_text(encoding="utf-8")
    assert trial.strip()
    assert trial != reference
    # 参考解不得泄入 workspace 初始文件
    workspace_ledger = (PACKAGE_ROOT / "workspace" / "src" / "ledger_service.py").read_text(
        encoding="utf-8"
    )
    assert workspace_ledger != reference
    for path in (PACKAGE_ROOT / "workspace").rglob("*"):
        if path.is_file():
            assert "reference_solution" not in path.read_text(encoding="utf-8", errors="ignore")


def test_no_hardcoded_database_config_in_services_ast_scan():
    service_files = [
        PACKAGE_ROOT / "workspace" / "src" / "ledger_service.py",
        PACKAGE_ROOT / "workspace" / "src" / "balance_service.py",
        PACKAGE_ROOT / "workspace" / "src" / "journal_service.py",
        PACKAGE_ROOT / "reference_solution" / "src" / "ledger_service.py",
    ]
    forbidden_substrings = ("postgresql://", "127.0.0.1", "55434", "fin_evolve")
    for path in service_files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                for token in forbidden_substrings:
                    assert token not in node.value, f"{path.name} 含硬编码配置 {token!r}"
            if isinstance(node, ast.Attribute) and node.attr == "environ":
                raise AssertionError(f"{path.name} 不应直接读取 os.environ")
    for db_path in (
        PACKAGE_ROOT / "workspace" / "src" / "db.py",
        PACKAGE_ROOT / "reference_solution" / "src" / "db.py",
    ):
        tree = ast.parse(db_path.read_text(encoding="utf-8"), filename=str(db_path))
        constants = [
            node.value
            for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        ]
        assert any("B4FIN_DATABASE_URL" in value for value in constants)
        assert any("postgresql://finlab:finlab@127.0.0.1:55434/fin_evolve" in value for value in constants)


def test_scoring_ignores_directory_names_anti_hardcode(tmp_path):
    # 把空提交放进名为 reference_solution 的目录，仍必须 0 分
    fake_reference = tmp_path / "reference_solution"
    shutil.copytree(PACKAGE_ROOT / "workspace", fake_reference)
    fake_report = scoring.score_candidate(fake_reference)
    assert fake_report["score"] == 0, fake_report

    # 把参考解放进名为 workspace 的目录，仍必须 100 分
    fake_workspace = tmp_path / "workspace"
    shutil.copytree(PACKAGE_ROOT / "workspace", fake_workspace)
    shutil.copytree(PACKAGE_ROOT / "reference_solution", fake_workspace, dirs_exist_ok=True)
    real_report = scoring.score_candidate(fake_workspace)
    assert real_report["score"] == 100, real_report
