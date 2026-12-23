"""验收标准 3/4/5/6 的交付物一致性与可核对性门禁。"""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

from scripts.generate_seed import build_seed_sql

ROOT = Path(__file__).resolve().parents[2]


def _function_exists(module_path: str, func_name: str) -> bool:
    path = ROOT / module_path
    if not path.exists():
        return False
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return any(
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name
        for node in ast.walk(tree)
    )


def test_acceptance_criteria_mapping_table_complete():
    doc = ROOT / "docs" / "orders" / "17042.md"
    assert doc.exists(), "缺少 docs/orders/17042.md"
    text = doc.read_text(encoding="utf-8")
    assert "验收标准 ↔ 测试" in text
    rows = {}
    for line in text.splitlines():
        m = re.match(r"^\|\s*标准\s*(\d)\s", line)
        if m:
            rows.setdefault(int(m.group(1)), []).append(line)
    assert set(rows) >= {1, 2, 3, 4, 5, 6}, f"验收标准映射缺行: {sorted(rows)}"
    for standard, lines in rows.items():
        for line in lines:
            assert line.count("|") >= 3, line
            refs = re.findall(r"`(task/tests/[^`]+::[A-Za-z0-9_]+)`", line)
            assert refs, f"标准 {standard} 行未写全测试函数名: {line}"
            for ref in refs:
                module_path, func = ref.split("::", 1)
                assert _function_exists(module_path, func), f"映射的测试不存在: {ref}"


def test_mutation_report_meets_threshold_and_columns():
    report_json = ROOT / "reports" / "mutation" / "report.json"
    report_md = ROOT / "reports" / "mutation" / "report.md"
    assert report_json.exists() and report_md.exists()
    data = json.loads(report_json.read_text(encoding="utf-8"))
    assert data["score_percent"] >= 70.0
    assert data["total"] == data["killed"] + data["survived"]
    assert data["total"] >= 10
    for mutant in data["mutants"]:
        assert {"id", "operator", "file", "line", "killed", "description"} <= set(mutant)
    md = report_md.read_text(encoding="utf-8")
    for column in ("变异算子", "注入点", "检出", "未检出", "得分"):
        assert column in md
    assert f"{data['killed']}/{data['total']}" in md


def test_milestones_graph_and_checkpoints_present():
    path = ROOT / "reports" / "milestones.md"
    assert path.exists(), "缺少 reports/milestones.md"
    text = path.read_text(encoding="utf-8")
    assert "```mermaid" in text and "graph LR" in text
    for node in ("M1", "M2", "M3", "M4"):
        assert node in text
    assert "M1" in text and "-->" in text
    for column in ("前置", "时间戳", "等待", "token", "检查点"):
        assert column in text
    assert re.search(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", text)
    for marker in ("0001", "0002", "22/22", "空提交", "反作弊"):
        assert marker in text


def test_audit_and_baseline_records_complete():
    audit = ROOT / "reports" / "audit" / "anti_cheat_audit.md"
    audit_json = ROOT / "reports" / "audit" / "anti_cheat_audit.json"
    trial = ROOT / "reports" / "audit" / "baseline_attempt" / "trial.md"
    assert audit.exists() and audit_json.exists() and trial.exists()
    audit_text = audit.read_text(encoding="utf-8")
    for section in ("威胁模型", "自动检查结果", "发现项与处置", "难度来源结论"):
        assert section in audit_text
    data = json.loads(audit_json.read_text(encoding="utf-8"))
    assert data["overall"] == "PASS"
    assert all(c["passed"] for c in data["checks"])
    trial_text = trial.read_text(encoding="utf-8")
    assert "失败路径" in trial_text and "failed" in trial_text.lower()
    assert "baseline_solution" in trial_text or "基线" in trial_text


def test_licenses_and_upstream_provenance():
    licenses = (ROOT / "LICENSES.md").read_text(encoding="utf-8")
    req_lines = [
        line.strip()
        for line in (ROOT / "task" / "requirements.txt").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    for line in req_lines:
        dist = re.match(r"^([A-Za-z0-9_.-]+)", line).group(1).lower().replace("_", "-")
        assert dist in licenses.lower(), f"LICENSES.md 缺少 {dist}"
    assert "task/LICENSE" in licenses
    assert "reports/licenses/dependency_licenses.md" in licenses
    own_license = (ROOT / "task" / "LICENSE").read_text(encoding="utf-8")
    assert "MIT License" in own_license
    seed_file = ROOT / "task" / "migrations" / "002_seed.sql"
    assert seed_file.read_text(encoding="utf-8") == build_seed_sql()


def test_harbor_manifest_environment_and_port_consistency():
    manifest_path = ROOT / "task" / "harbor.yaml"
    assert manifest_path.exists()
    manifest_text = manifest_path.read_text(encoding="utf-8")
    for rel in (
        "task/instruction.md",
        "task/README.md",
        "task/environment/Dockerfile",
        "task/docker-compose.yml",
        "task/requirements.txt",
        "task/migrations/001_init.sql",
        "task/migrations/002_seed.sql",
        "task/migrations/runner.py",
        "task/tests",
        "reports/mutation/report.md",
        "reports/milestones.md",
        "reports/audit/anti_cheat_audit.md",
        "LICENSES.md",
    ):
        assert rel in manifest_text, f"harbor.yaml 未声明 {rel}"
        assert (ROOT / rel).exists(), f"harbor.yaml 指向不存在的文件: {rel}"
    compose = (ROOT / "task" / "docker-compose.yml").read_text(encoding="utf-8")
    readme = (ROOT / "task" / "README.md").read_text(encoding="utf-8")
    dockerfile = (ROOT / "task" / "environment" / "Dockerfile").read_text(encoding="utf-8")
    assert '"8000:8000"' in compose and '"5432:5432"' in compose
    assert "http://127.0.0.1:8000/health" in readme
    assert "postgresql+psycopg://emr:emr_local_only@127.0.0.1:5432/emr" in readme
    assert "EXPOSE 8000" in dockerfile
    assert "postgres:14.15-alpine" in compose
    from task.config import DEFAULTS

    assert DEFAULTS["EMR_PORT"] == "8000"
