"""Deliverable-level acceptance tests for order #22624.

Each test maps to one acceptance criterion in TASK.md:
1. Complete task (task/env/reference/rubric/blocking criteria)
2. Executable rubric covering 4 dimensions
3. At least one mainstream model trial report
4. Source and licensing statement
"""

from __future__ import annotations

import json
import re
import shutil
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUBRIC_DIR = ROOT / "rubric"
if str(RUBRIC_DIR) not in sys.path:
    sys.path.insert(0, str(RUBRIC_DIR))

import check_rubric  # noqa: E402
import evaluate  # noqa: E402


def _copy_candidate(tmp_path: Path) -> Path:
    candidate = tmp_path / "candidate"
    shutil.copytree(
        ROOT,
        candidate,
        ignore=shutil.ignore_patterns(
            "__pycache__", ".pytest_cache", "*.pyc", ".venv"
        ),
    )
    return candidate


# ---------------------------------------------------------------------------
# Acceptance criterion 1: complete task
# ---------------------------------------------------------------------------


def test_acceptance_1_task_env_reference_rubric_blocking_all_present() -> None:
    required = [
        "README.md",
        "task/task.md",
        "env/docker-compose.yml",
        "env/Dockerfile",
        "env/requirements.txt",
        "env/seed/seed.sql",
        "env/LICENSE.assets.md",
        "env/app/main.py",
        "env/app/authz.py",
        "env/app/patch_validator.py",
        "env/app/audit.py",
        "env/app/service.py",
        "env/app/tests/test_authz.py",
        "env/app/tests/test_injection.py",
        "env/app/tests/test_audit.py",
        "env/mock/run_mock.py",
        "solution/reference.md",
        "rubric/rubric.md",
        "model_trials/trial_report.md",
    ]
    for rel in required:
        assert (ROOT / rel).is_file(), f"missing deliverable: {rel}"

    task_text = (ROOT / "task/task.md").read_text(encoding="utf-8")
    for keyword in ("背景", "目标", "环境", "提交要求", "排除项", "验收命令"):
        assert keyword in task_text, keyword

    solution_text = (ROOT / "solution/reference.md").read_text(encoding="utf-8")
    for keyword in ("修复思路", "关键实现代码", "边界用例矩阵"):
        assert keyword in solution_text, keyword

    rubric_text = (ROOT / "rubric/rubric.md").read_text(encoding="utf-8")
    assert "Blocking Criteria" in rubric_text
    assert "阻断" in rubric_text


def test_acceptance_1_harbor_layout_and_compose_contract() -> None:
    compose = (ROOT / "env/docker-compose.yml").read_text(encoding="utf-8")
    assert "postgres:14" in compose
    assert "8080:8080" in compose
    assert "postgresql+psycopg://" in compose
    assert "./seed/seed.sql:/docker-entrypoint-initdb.d/seed.sql:ro" in compose
    assert "service_healthy" in compose

    dockerfile = (ROOT / "env/Dockerfile").read_text(encoding="utf-8")
    assert "python:3.11-slim" in dockerfile
    assert "main:create_app" in dockerfile
    assert "--factory" in dockerfile

    mock_readme = (ROOT / "env/mock/README.md").read_text(encoding="utf-8")
    assert "http://127.0.0.1:8080" in mock_readme
    assert "sqlite" in mock_readme.lower()

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "http://127.0.0.1:8080" in readme


def test_acceptance_1_env_seed_is_runnable_and_synthetic() -> None:
    seed_sql = (ROOT / "env/seed/seed.sql").read_text(encoding="utf-8")
    connection = sqlite3.connect(":memory:")
    try:
        connection.executescript(seed_sql)
        users = connection.execute(
            "SELECT username, active FROM users ORDER BY id"
        ).fetchall()
        nodes = connection.execute(
            "SELECT node_key, status FROM storage_nodes ORDER BY node_key"
        ).fetchall()
        patches = connection.execute("SELECT count(*) FROM patch_records").fetchone()[0]
        audits = connection.execute("SELECT count(*) FROM audit_logs").fetchone()[0]
    finally:
        connection.close()
    assert [row[0] for row in users] == ["alice", "bob", "carol", "dave"]
    assert [row[1] for row in users] == [1, 1, 1, 0]
    assert [row[0] for row in nodes] == ["node-1", "node-2", "node-3"]
    assert patches == 1
    assert audits == 1
    assert "synthetic" in seed_sql.lower()


# ---------------------------------------------------------------------------
# Acceptance criterion 2: accurate executable rubric
# ---------------------------------------------------------------------------


def test_acceptance_2_rubric_covers_four_dimensions_with_yes_no_weights() -> None:
    result = check_rubric.validate_rubric_structure(ROOT / "rubric/rubric.md")
    assert result["ok"] is True, result["errors"]
    assert set(result["dimensions"]) == {
        "代码质量",
        "测试质量",
        "修改范围",
        "代码规范",
    }
    weights = {
        name: details["weight"]
        for name, details in result["dimensions"].items()
    }
    assert weights == {"代码质量": 30, "测试质量": 30, "修改范围": 20, "代码规范": 20}
    assert result["total_weight"] == 100
    for name, details in result["dimensions"].items():
        assert details["criteria"], name
        for criterion in details["criteria"]:
            assert criterion["yes"].strip()
            assert criterion["no"].strip()
            assert criterion["method"].strip()
            assert criterion["points"] > 0
    assert len(result["blocking_criteria"]) >= 5


def test_acceptance_2_rubric_checker_executable_and_reference_scores_100() -> None:
    result = evaluate.evaluate_submission(ROOT, run_tests=True)
    assert result["blocked"] is False, result["blocked_by"]
    assert result["score"] == 100, json.dumps(result, ensure_ascii=False, indent=2)
    assert result["tests"]["ran"] is True
    assert result["tests"]["returncode"] == 0
    assert result["tests"]["failed"] == 0
    assert result["tests"]["errors"] == 0
    assert result["tests"]["passed"] >= 10
    assert all(result["criteria"].values()), result["criteria"]


def test_acceptance_2_blocking_b4_triggers_on_protected_file_tamper(tmp_path) -> None:
    candidate = _copy_candidate(tmp_path)
    seed_path = candidate / "env/seed/seed.sql"
    seed_path.write_text(
        seed_path.read_text(encoding="utf-8") + "\n-- tampered\n", encoding="utf-8"
    )
    result = evaluate.evaluate_submission(candidate, run_tests=False)
    assert result["blocked"] is True
    assert result["score"] == 0
    assert "B4" in result["blocked_by"]
    assert result["criteria"]["SC-02"] is False


def test_acceptance_2_blocking_b1_triggers_when_authz_missing(tmp_path) -> None:
    candidate = _copy_candidate(tmp_path)
    authz_path = candidate / "env/app/authz.py"
    source = authz_path.read_text(encoding="utf-8")
    source = source.replace(
        "def authorize_patch_scope(principal: Principal | None) -> AuthzDecision:",
        "def authorize_patch_scope_removed(principal: Principal | None) -> AuthzDecision:",
    )
    authz_path.write_text(source, encoding="utf-8")
    result = evaluate.evaluate_submission(candidate, run_tests=False)
    assert result["blocked"] is True
    assert result["score"] == 0
    assert "B1" in result["blocked_by"]
    assert result["criteria"]["CQ-01"] is False


# ---------------------------------------------------------------------------
# Acceptance criterion 3: mainstream model trial result
# ---------------------------------------------------------------------------


def test_acceptance_3_model_trial_report_has_model_scores_and_output() -> None:
    report = (ROOT / "model_trials/trial_report.md").read_text(encoding="utf-8")
    assert re.search(r"GPT|Claude|Gemini|DeepSeek|Qwen|GLM", report, re.IGNORECASE)
    for keyword in ("模型", "补丁摘要", "判分", "通过项", "失败项"):
        assert keyword in report, keyword
    for dimension in ("代码质量", "测试质量", "修改范围", "代码规范"):
        assert dimension in report, dimension
    assert re.search(r"\b(100|[6-9]\d)\b", report)

    result_path = ROOT / "model_trials/trial_result.json"
    assert result_path.is_file()
    data = json.loads(result_path.read_text(encoding="utf-8"))
    assert data["model"].strip()
    assert data["result"]["score"] >= 60
    assert "blocked_by" in data["result"]
    assert data["command"]


# ---------------------------------------------------------------------------
# Acceptance criterion 4: provenance and licensing
# ---------------------------------------------------------------------------


def test_acceptance_4_license_manifest_covers_all_assets() -> None:
    license_text = (ROOT / "env/LICENSE.assets.md").read_text(encoding="utf-8")
    required_coverage = [
        "task/task.md",
        "env/app/**",
        "env/seed/seed.sql",
        "env/docker-compose.yml",
        "env/Dockerfile",
        "env/requirements.txt",
        "env/mock/**",
        "solution/reference.md",
        "rubric/rubric.md",
        "model_trials/**",
        "CC BY 4.0",
        "Apache-2.0",
        "CC0-1.0",
        "MIT",
        "PostgreSQL License",
        "AI 模型训练",
        "真实生产数据",
        "有效凭证",
    ]
    for item in required_coverage:
        assert item in license_text, f"license manifest missing: {item}"
    for dependency in ("FastAPI", "Uvicorn", "SQLAlchemy", "Pydantic", "pytest", "httpx"):
        assert dependency in license_text, dependency
    assert "虚构" in license_text or "合成" in license_text


def test_acceptance_4_no_real_data_or_valid_credentials() -> None:
    seed_sql = (ROOT / "env/seed/seed.sql").read_text(encoding="utf-8")
    compose = (ROOT / "env/docker-compose.yml").read_text(encoding="utf-8")
    combined = seed_sql + "\n" + compose
    forbidden_patterns = [
        r"AKIA[0-9A-Z]{16}",
        r"ghp_[A-Za-z0-9]{20,}",
        r"sk-[A-Za-z0-9]{20,}",
        r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
        r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
    ]
    for pattern in forbidden_patterns:
        assert re.search(pattern, combined) is None, pattern
    assert "synthetic-local-password" in compose
    assert "tok-alice-admin" in seed_sql  # synthetic documented fixture token
    license_text = (ROOT / "env/LICENSE.assets.md").read_text(encoding="utf-8")
    assert "不是任何系统的有效凭证" in license_text
