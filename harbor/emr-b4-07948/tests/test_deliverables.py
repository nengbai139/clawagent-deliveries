"""验收标准 1~6 的交付物自检（每条验收标准对应一个测试函数）。"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _text(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_acceptance_criterion_1_environment_complete() -> None:
    required = [
        "README.md",
        "Dockerfile",
        "docker-compose.yml",
        "requirements.txt",
        "db/migrations/001_init.sql",
        "db/migrations/001_init.down.sql",
        "db/migrations/002_fault_inject.sql",
        "db/migrations/002_fault_inject.down.sql",
        "db/migrations/003_recover.sql",
        "db/migrations/003_recover.down.sql",
        "scripts/seed_data.py",
        "scripts/fault_inject.py",
        "scripts/lock_holder.py",
        "scripts/reference_solution.py",
        "scripts/run_mutation.py",
        "scripts/run_ai_trial.py",
        "scripts/anticheat_audit.py",
        "scripts/config.py",
        "scripts/config_scan.py",
        "scripts/verify_environment.py",
        "tests/test_grader.py",
        "tests/mutation_report.md",
        "docs/milestones.md",
        "audit/ai_trial.md",
        "audit/anticheat_audit.md",
        "audit/sources.md",
    ]
    missing = [rel for rel in required if not (ROOT / rel).is_file()]
    assert missing == []
    readme = _text("README.md")
    assert "docker compose up --build -d" in readme
    assert "tests/test_grader.py" in readme
    assert "postgres:14" in _text("docker-compose.yml")
    grader_source = _text("tests/test_grader.py")
    test_functions = re.findall(r"^def (test_\w+)\(", grader_source, flags=re.M)
    assert len(test_functions) >= 15


def test_acceptance_criterion_2_reference_passes_and_empty_fails() -> None:
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tmp:
        out_path = Path(tmp.name)
    env = dict(os.environ)
    env["EMR_HARBOR_ROOT"] = str(ROOT)
    try:
        proc = subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts" / "verify_environment.py"),
                "--quiet",
                "--json-out",
                str(out_path),
            ],
            cwd=ROOT,
            env=env,
            text=True,
            capture_output=True,
            timeout=180,
        )
        assert proc.returncode == 0, proc.stdout + proc.stderr
        summary = json.loads(out_path.read_text(encoding="utf-8"))
    finally:
        out_path.unlink(missing_ok=True)
    assert summary["ok"] is True
    assert summary["grader_tests_total"] >= 15
    assert summary["assert_statements_in_test_grader"] >= 15
    ref = summary["reference_solution"]["grader"]
    assert ref["passed"] == ref["tests"] and ref["failed"] == 0
    empty = summary["empty_submission"]
    assert empty["returncode"] != 0
    assert empty["failed"] >= 10


def test_acceptance_criterion_3_mutation_report_valid() -> None:
    report = _text("tests/mutation_report.md")
    m_count = re.search(r"变异体数量：(\d+)", report)
    m_rate = re.search(r"杀灭率：(\d+)/(\d+) = \*\*([\d.]+)%\*\*", report)
    assert m_count is not None
    assert m_rate is not None
    mutants = int(m_count.group(1))
    killed, scored, rate = int(m_rate.group(1)), int(m_rate.group(2)), float(m_rate.group(3))
    assert mutants >= 8
    assert scored == mutants
    assert 80.0 <= rate < 100.0
    rows = re.findall(r"^\| (M\d+) \|.*\*\*(killed|survived)\*\* \|", report, flags=re.M)
    assert len(rows) == mutants
    statuses = [r[1] for r in rows]
    assert statuses.count("killed") == killed
    assert statuses.count("survived") == mutants - killed
    assert "存活变异体说明" in report
    assert "tests/test_grader.py:" in report
    assert "M12" in report and "survived" in report


def test_acceptance_criterion_4_milestones_document_complete() -> None:
    doc = _text("docs/milestones.md")
    assert "```mermaid" in doc
    assert re.search(r"graph (TD|LR|TB)", doc) is not None
    assert "-->" in doc
    milestones = re.findall(r"^### (M\d+)\b", doc, flags=re.M)
    assert len(milestones) >= 6
    assert len(set(milestones)) >= 6
    assert doc.count("检查点命令") >= len(milestones)
    assert doc.count("完成判据") >= len(milestones)
    commands = re.findall(r"^\s*python (?:scripts/| -m pytest)", doc, flags=re.M)
    assert len(commands) >= len(milestones)
    assert "时间戳" in doc and "Token" in doc


def test_acceptance_criterion_5_model_trial_and_anticheat_audit_complete() -> None:
    trial_md = _text("audit/ai_trial.md")
    for token in [
        "模型（请求 / 返回）",
        "输入提示（完整）",
        "模型原始输出",
        "解析后的恢复计划",
        "Token 记录",
        "审计结论",
        "模型未通过判分的步骤",
    ]:
        assert token in trial_md
    raw = json.loads(_text("audit/ai_trial_raw.json"))
    grader = raw["grader"]
    assert grader["passed"] + grader["failed"] == grader["tests"]
    assert f"passed={grader['passed']}，failed={grader['failed']}" in trial_md
    pass_rows = len(re.findall(r"^\| `test_\w+` \| PASS \|", trial_md, flags=re.M))
    fail_rows = len(re.findall(r"^\| `test_\w+` \| FAIL \|", trial_md, flags=re.M))
    assert pass_rows == grader["passed"]
    assert fail_rows == grader["failed"]

    anticheat = json.loads(_text("audit/anticheat_summary.json"))
    assert anticheat["ok"] is True
    probes = {p["name"]: p for p in anticheat["probes"]}
    assert set(probes) == {"empty", "delete_only", "fake_log_only", "skip_terminate"}
    assert all(p["blocked"] for p in probes.values())
    assert probes["empty"]["grader"]["failed"] >= 10
    assert probes["delete_only"]["grader"]["failed"] > 0
    assert probes["fake_log_only"]["grader"]["failed"] > 0
    assert probes["skip_terminate"]["blocked"] is True
    assert anticheat["grader_integrity"]["ok"] is True
    assert anticheat["grader_integrity"]["unchanged"] is True
    anticheat_md = _text("audit/anticheat_audit.md")
    for token in ["empty", "delete_only", "fake_log_only", "skip_terminate", "判分源码完整性"]:
        assert token in anticheat_md


def test_acceptance_criterion_6_sources_and_licenses_complete() -> None:
    sources = _text("audit/sources.md")
    urls = re.findall(r"https?://[^\s\)]+", sources)
    assert len(urls) >= 4
    for license_name in [
        "Python Software Foundation License Version 2",
        "MIT License",
        "GNU Lesser General Public License v3.0",
        "PostgreSQL License",
    ]:
        assert license_name in sources
    assert "原创，可授权模型训练与评测并允许改写加工" in sources
    assert "虚构" in sources
    assert "脱敏" in sources
    assert "不含真实生产数据" in sources or "不含真实生产数据、个人隐私" in sources
    assert "有效凭证" in sources
    for file_name in ["seed_data.py", "fault_inject.py", "db/migrations", "tests/test_grader.py"]:
        assert file_name in sources
