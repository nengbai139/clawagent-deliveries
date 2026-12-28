"""订单 17032 验收标准 4/5/6：里程碑、模型试做+反作弊审计、来源与授权。"""
from __future__ import annotations

import re
from pathlib import Path

from harbor_ecom_perf.grader.checks.anti_cheat_check import audit_grader

HARBOR = Path(__file__).resolve().parents[2] / "harbor_ecom_perf"


def test_acceptance4_milestones_dependency_graph_and_checkpoints():
    text = (HARBOR / "MILESTONES.md").read_text(encoding="utf-8")
    for milestone in ["M1", "M2", "M3", "M4", "M5"]:
        assert f"### {milestone}" in text, milestone
    assert "```mermaid" in text
    graph = text.split("```mermaid", 1)[1].split("```", 1)[0]
    assert "graph TD" in graph or "flowchart" in graph
    edges = re.findall(r"M\d\s*-->\s*M\d", graph)
    assert len(edges) >= 4, graph
    assert "M1 --> M2" in graph
    assert "M2 --> M4" in graph
    assert "M4 --> M5" in graph

    # Every milestone section must state a runnable command + pass threshold.
    sections = re.split(r"^### ", text, flags=re.MULTILINE)[1:]
    for section in sections:
        if not re.match(r"M[1-6]\b", section):
            continue
        title = section.splitlines()[0]
        assert "检查点命令" in section, title
        assert "python -m grader" in section or "pytest" in section, title
        assert "通过阈值" in section, title
        assert "退出码" in section or "survived=0" in section or "passed" in section, title

    # Timestamp / wait-duration / token record block must exist.
    assert "时间戳 / 等待时长 / token 记录" in text
    assert "开始时间" in text and "结束时间" in text and "墙钟时长" in text and "token 记录" in text
    assert re.search(r"2026-12-28 14:\d\d", text)


def test_acceptance5_model_trial_and_anti_cheat_audit():
    trial = (HARBOR / "model_trial.md").read_text(encoding="utf-8")
    assert "模型名" in trial and "deepseek-flash" in trial
    assert "跑分" in trial and "失败点" in trial
    assert "wall" not in trial.lower() or "用时" in trial
    assert "墙钟用时" in trial or "用时" in trial
    assert "727.539 RPS" in trial and "800 RPS" in trial
    assert "P95" in trial and "210.0 ms" in trial
    assert "正确性" in trial and "15/15" in trial
    assert "exit=1" in trial or "exit 1" in trial
    assert (HARBOR / "model_trial/attempt/src/api/order.py").is_file()
    assert (HARBOR / "model_trial/attempt/src/db.py").is_file()
    assert "token" in trial

    audit_text = (HARBOR / "anti_cheat_audit.md").read_text(encoding="utf-8")
    for required in [
        "grader/run.py",
        "grader/config.py",
        "grader/locustfile.py",
        "grader/checks/capacity_check.py",
        "grader/checks/correctness_check.py",
        "grader/checks/mutation_check.py",
        "findings\": []",
        "行级",
        "L91-L125",
        "L239",
    ]:
        assert required in audit_text, required
    assert "无答案硬编码" in audit_text and "无隐藏后门" in audit_text
    assert "审计时间" in audit_text

    result = audit_grader(HARBOR)
    assert result["passed"] is True
    assert result["findings"] == []
    scanned_files = {item["file"] for item in result["scanned"]}
    assert scanned_files == {
        "grader/run.py",
        "grader/config.py",
        "grader/locustfile.py",
        "grader/checks/capacity_check.py",
        "grader/checks/correctness_check.py",
        "grader/checks/mutation_check.py",
    }


def test_acceptance6_sources_and_license():
    sources = (HARBOR / "SOURCES.md").read_text(encoding="utf-8")
    license_text = (HARBOR / "LICENSE.md").read_text(encoding="utf-8")

    for path in [
        "TASK.md",
        "docker-compose.yml",
        "Dockerfile",
        "requirements.txt",
        "workspace/migration/up.sql",
        "workspace/migration/seed.sql",
        "workspace/src/api/order.py",
        "reference_solution/src/api/order.py",
        "reference_solution/src/db.py",
        "reference_solution/migration/up.sql",
        "grader/run.py",
        "grader/checks/capacity_check.py",
        "grader/checks/correctness_check.py",
        "grader/checks/mutation_check.py",
        "mutation_test/report.md",
        "MILESTONES.md",
        "model_trial.md",
        "anti_cheat_audit.md",
    ]:
        assert f"`{path}`" in sources, path

    assert "本单原创" in sources
    assert "允许用于 AI 模型训练、评测与改写加工" in sources
    assert "不含真实生产数据" in sources or "不含**真实生产数据" in sources
    assert "MIT" in sources and "BSD-3-Clause" in sources and "PostgreSQL License" in sources
    for dep in ["FastAPI", "SQLAlchemy", "PostgreSQL", "Redis", "locust", "pytest"]:
        assert dep in sources, dep
    assert "synthetic-user-" in sources and "200 个 `synthetic-product-*`" in sources

    assert "MIT License" in license_text
    assert "覆盖 `harbor_ecom_perf/`" in license_text or "覆盖" in license_text
    assert "AI 模型训练、评测与改写加工" in license_text
    assert "Permission is hereby granted" in license_text
    assert "docs/orders/17032.md" in license_text

    # No real credentials / e-mail addresses in shipped source files.
    for path in list(HARBOR.rglob("*.sql")) + list(HARBOR.rglob("*.py")) + list(HARBOR.rglob("*.yml")):
        if "__pycache__" in path.parts:
            continue
        content = path.read_text(encoding="utf-8")
        assert "@gmail.com" not in content and "@qq.com" not in content
        assert "AKIA" not in content and "-----BEGIN PRIVATE KEY-----" not in content
