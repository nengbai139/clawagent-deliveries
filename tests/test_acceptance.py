"""订单 17387 验收标准 1–6 的可执行检查。

每条验收标准对应一个 test_criterion_N_* 函数；docs/orders/17387.md 的
「验收标准 ↔ 测试」表逐条指向这里的全名。
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

from grading.grader import grade
from solution import empty_submission
from solution import migrate_and_backfill as pipeline
from solution.config import PipelineSettings
from solution.db import connect

ROOT = Path(__file__).resolve().parents[1]


def mock_settings() -> PipelineSettings:
    return PipelineSettings.from_env(
        {
            "PIPELINE_BACKEND": "mock",
            "PIPELINE_DSN": "",
            "PIPELINE_AMOUNT_SCALE": "4",
            "PIPELINE_AMOUNT_TOLERANCE": "0.0001",
            "PIPELINE_BATCH_SIZE": "500",
            "PIPELINE_LOCK_TIMEOUT_MS": "5000",
        }
    )


def tiny_seed() -> dict:
    return {
        "tenants": [{"id": "t-acc", "name": "Acceptance（虚构）", "status": "active"}],
        "plans": [
            {
                "id": "p-acc",
                "tenant_id": "t-acc",
                "code": "api-call",
                "unit_price": "0.1000",
                "currency": "USD",
            }
        ],
        "users": [
            {"id": "u-acc", "tenant_id": "t-acc", "email": "acc@t-acc.example.test"}
        ],
        "usage_events": [
            {
                "tenant_id": "t-acc",
                "event_id": "evt-acc-1",
                "user_id": "u-acc",
                "plan_code": "api-call",
                "quantity": 1,
                "occurred_at": "2026-01-10T00:00:00+00:00",
            }
        ],
    }


# ---------------------------------------------------------------------------
# 验收标准 1：Harbor 任务环境齐全、环境可稳定复现
# ---------------------------------------------------------------------------
def test_criterion_1_harbor_task_environment_is_complete_and_reproducible(tmp_path):
    required = [
        "task.md",
        "docker-compose.yml",
        "requirements-pipeline.txt",
        "harbor/task.toml",
        "harbor/Dockerfile",
        "harbor/solution/solve.sh",
        "harbor/tests/test.sh",
        "db/migrations/001_up.sql",
        "db/migrations/001_down.sql",
        "solution/migrate_and_backfill.py",
        "solution/config.py",
        "solution/db.py",
        "solution/empty_submission.py",
        "mock_pg.py",
        "grading/grader.py",
        "tests/test_pipeline.py",
        "fixtures/seed_usage.py",
        "fixtures/usage_events.json",
        "scripts/check_no_hardcode.py",
        "scripts/show_pipeline_flow.py",
        "docs/orders/17387.md",
    ]
    missing = [rel for rel in required if not (ROOT / rel).is_file()]
    assert missing == [], f"缺少交付物：{missing}"

    # 端口一致性：docker-compose 映射、文档连接串必须指向同一个端口 55432
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "55432:5432" in compose
    assert "postgres:14" in compose
    docs = (ROOT / "docs/orders/17387.md").read_text(encoding="utf-8")
    assert "127.0.0.1:55432" in docs
    assert "postgresql://pipeline:pipeline@127.0.0.1:55432/pipeline_test" in docs

    # task.md 含任务说明 / 空库启动口径
    task = (ROOT / "task.md").read_text(encoding="utf-8")
    for keyword in ("SaaS 多租户", "usage_events", "billing_runs", "空库", "NUMERIC(20,4)"):
        assert keyword in task, f"task.md 缺少 {keyword}"

    # 种子数据可由脚本确定性重生成（逐字节一致）
    out = tmp_path / "regen.json"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "fixtures" / "seed_usage.py"), "--out", str(out)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert out.read_bytes() == (ROOT / "fixtures" / "usage_events.json").read_bytes()

    # 无硬编码参数：AST 扫描通过
    scan = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "check_no_hardcode.py")],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    assert scan.returncode == 0, scan.stdout + scan.stderr
    report = json.loads(scan.stdout)
    assert report["passed"] is True
    assert report["banned_literals"] == []
    assert report["env_access"] == []
    assert report["settings_attrs_missing"] == []


# ---------------------------------------------------------------------------
# 验收标准 2：参考解通过判分，空提交不通过
# ---------------------------------------------------------------------------
def test_criterion_2_reference_solution_passes_and_empty_submission_fails():
    cfg = mock_settings()

    db_empty = connect(cfg)
    try:
        empty_result = empty_submission.run(cfg, db=db_empty)
        assert empty_result["statements"] == ["SELECT 1"]
        assert db_empty.list_tables() == []
        empty_grade = grade(db_empty, tolerance=cfg.amount_tolerance)
        assert empty_grade.passed is False
    finally:
        db_empty.close()

    db_ref = connect(cfg)
    try:
        result = pipeline.run(cfg, seed=tiny_seed(), db=db_ref)
        assert result["tables"] == 5
        assert result["inserted"] == 1
        ref_grade = grade(db_ref, tolerance=cfg.amount_tolerance)
        assert ref_grade.passed is True, [c.to_dict() for c in ref_grade.checks]
    finally:
        db_ref.close()


# ---------------------------------------------------------------------------
# 验收标准 3：测试经变异测试验证并附结果
# ---------------------------------------------------------------------------
def test_criterion_3_mutation_testing_verified_with_report():
    report_path = ROOT / "tests" / "mutation_report.md"
    results_path = ROOT / "tests" / "mutation_results.json"
    assert report_path.is_file(), "缺少 tests/mutation_report.md"
    assert results_path.is_file(), "缺少 tests/mutation_results.json"

    data = json.loads(results_path.read_text(encoding="utf-8"))
    assert data["tool"].startswith("mutmut")
    assert data["survived"] <= data["threshold"] == 2
    assert data["total"] == data["killed"] + data["survived"]
    assert data["killed"] > 0
    assert isinstance(data["mutants"], list) and len(data["mutants"]) == data["total"]

    report = report_path.read_text(encoding="utf-8")
    assert "| 变异算子 | 被杀 | 存活 |" in report
    assert "mutmut" in report
    assert f"survived={data['survived']}" in report or f"存活 {data['survived']}" in report
    # 详细表每行都要有 位置 / 算子 / 结果
    for mutant in data["mutants"]:
        assert mutant["status"] in ("killed", "survived")


# ---------------------------------------------------------------------------
# 验收标准 4：里程碑拆解、依赖图、各里程碑检查点
# ---------------------------------------------------------------------------
def test_criterion_4_milestones_dependency_graph_and_checkpoints():
    plan_path = ROOT / "milestones" / "plan.md"
    graph_path = ROOT / "milestones" / "dependency_graph.md"
    assert plan_path.is_file() and graph_path.is_file()

    plan = plan_path.read_text(encoding="utf-8")
    sections = re.split(r"^###\s+M(\d+)\b", plan, flags=re.MULTILINE)
    # re.split 产生 [前缀, M1号, M1内容, M2号, M2内容, ...]
    milestones = {sections[i]: sections[i + 1] for i in range(1, len(sections), 2)}
    assert sorted(milestones) == ["1", "2", "3", "4"], f"里程碑不齐：{sorted(milestones)}"
    for number, body in milestones.items():
        assert "检查点" in body, f"M{number} 缺检查点"
        checkpoints = [ln for ln in body.splitlines() if re.match(r"^\s*[-*]\s+\S", ln)]
        assert len(checkpoints) >= 2, f"M{number} 检查点少于 2 条"
        assert "产物" in body or "产出" in body
        assert re.search(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", body), f"M{number} 缺时间戳"
        assert "token" in body.lower(), f"M{number} 缺 token 记录"
        assert "等待" in body or "耗时" in body, f"M{number} 缺等待时长"

    graph = graph_path.read_text(encoding="utf-8")
    assert "```mermaid" in graph and "graph" in graph
    assert all(f"M{i}" in graph for i in range(1, 5))
    edges = re.findall(r"M(\d)\s*-->\s*M(\d)", graph)
    assert edges, "依赖图没有有向边"
    for src, dst in edges:
        assert int(src) < int(dst), f"依赖图必须无环且按序：M{src}->M{dst}"
    assert len(edges) >= 3


# ---------------------------------------------------------------------------
# 验收标准 5：模型试做与反作弊审计记录
# ---------------------------------------------------------------------------
def test_criterion_5_model_trial_and_anti_cheat_audit_records():
    trial_path = ROOT / "audit" / "model_trial.md"
    audit_path = ROOT / "audit" / "anti_cheat.md"
    assert trial_path.is_file() and audit_path.is_file()

    trial = trial_path.read_text(encoding="utf-8")
    for keyword in ("模型", "提示词", "失败步骤", "人工修正", "时间戳", "token"):
        assert keyword in trial, f"model_trial.md 缺少 {keyword}"
    assert "deepseek" in trial.lower() or "模型名" in trial

    audit = audit_path.read_text(encoding="utf-8")
    assert "| 检查项 | 结果 | 风险 | 真人结论 |" in audit
    rows = [
        ln
        for ln in audit.splitlines()
        if ln.startswith("|") and "检查项" not in ln and "---" not in ln and ln.strip("| ").strip()
    ]
    assert len(rows) >= 6, "反作弊审计检查项不足"


# ---------------------------------------------------------------------------
# 验收标准 6：来源与授权说明
# ---------------------------------------------------------------------------
def test_criterion_6_sources_and_licensing_complete():
    sources_path = ROOT / "SOURCES.md"
    assert sources_path.is_file()
    text = sources_path.read_text(encoding="utf-8")
    assert "| 文件 | 来源 | 许可证 | AI 训练授权 |" in text

    rows: dict[str, list[str]] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("|") or "---" in line or "文件" in line:
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 4:
            continue
        match = re.match(r"`([^`]+)`", cells[0])
        if not match:
            continue
        rows[match.group(1)] = cells[1:4]

    deliverable_globs = [
        "task.md",
        "docker-compose.yml",
        "requirements-pipeline.txt",
        "SOURCES.md",
        "docs/orders/17387.md",
        "harbor/**/*",
        "db/migrations/*",
        "solution/*.py",
        "grading/*.py",
        "mock_pg.py",
        "tests/test_pipeline.py",
        "tests/test_acceptance.py",
        "fixtures/seed_usage.py",
        "fixtures/usage_events.json",
        "scripts/check_no_hardcode.py",
        "scripts/show_pipeline_flow.py",
        "scripts/mutation_report.py",
        "scripts/run_mutation_tests.sh",
        "milestones/*",
        "audit/*",
    ]
    deliverables: set[str] = set()
    for pattern in deliverable_globs:
        for path in ROOT.glob(pattern):
            if path.is_file() and "__pycache__" not in path.parts:
                deliverables.add(path.relative_to(ROOT).as_posix())

    missing = sorted(deliverables - set(rows))
    assert missing == [], f"SOURCES.md 未覆盖：{missing}"
    for path in sorted(deliverables):
        source, license_name, ai_auth = rows[path]
        assert source, f"{path} 缺来源"
        assert license_name, f"{path} 缺许可证"
        assert ("允许" in ai_auth) or ("是" in ai_auth), f"{path} 未声明允许 AI 训练：{ai_auth}"
