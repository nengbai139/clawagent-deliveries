"""验收标准 ↔ 自动化测试：每条验收标准对应一个可复核测试。

运行：python3 -m pytest tests_acceptance/test_deliverables.py -q
（需要 DATABASE_URL 指向可连接的 PostgreSQL，默认 docker-compose 映射端口 55433）
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse, urlunparse

import psycopg2
import pytest
import yaml

PKG = Path(__file__).resolve().parent.parent
DEFAULT_DSN = "postgresql://clearing:clearing@127.0.0.1:55433/clearing"


def _dsn() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_DSN)


def _run(cmd, env=None, timeout=180):
    return subprocess.run(
        cmd,
        cwd=PKG,
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


REQUIRED_FILES = [
    "README.md",
    "LICENSE",
    "LICENSE.assets.md",
    "Dockerfile",
    "docker-compose.yml",
    "harbor/task.yaml",
    "harbor/instruction.md",
    "migrations/V1__init_tables.sql",
    "migrations/V2__seed_data.sql",
    "migrations/up.sh",
    "migrations/down.sh",
    "solution/src/config.py",
    "solution/src/txn_lock.py",
    "solution/src/clearing_service.py",
    "solution/src/settlement_service.py",
    "solution/src/recon_service.py",
    "solution/tests/test_clearing.py",
    "grading/grading_tests.py",
    "grading/run_grading.py",
    "grading/run.sh",
    "mutation/run_mutation.py",
    "mutation/results.json",
    "mutation/report.md",
    "mutation/run_log.txt",
    "milestones/plan.md",
    "audit/model_trial.md",
    "scripts/check_no_hardcode.py",
]


def test_ac1_task_environment_complete_and_reproducible():
    """标准1：Harbor 任务环境（任务说明/环境/参考解/判分测试）齐全且可稳定复现。"""
    missing = [rel for rel in REQUIRED_FILES if not (PKG / rel).is_file()]
    assert missing == [], f"missing deliverables: {missing}"

    task = yaml.safe_load((PKG / "harbor/task.yaml").read_text(encoding="utf-8"))
    assert task["name"] == "b4-clearing-settlement"
    assert task["domain"] == "payment-clearing-settlement"
    assert task["difficulty"] == "hard"
    assert (PKG / task["instruction"]).is_file()
    assert task["environment"]["compose_file"] == "docker-compose.yml"
    assert "55433:5432" in task["environment"]["ports"]
    assert task["environment"]["env"]["DATABASE_URL"].endswith("@127.0.0.1:55433/clearing")
    assert task["grading"]["expected_passed"] == 7
    assert task["grading"]["empty_submission_exit_code"] == 1
    for rel in task["deliverables"].values():
        assert (PKG / rel).exists(), f"deliverable missing: {rel}"

    compose = yaml.safe_load((PKG / "docker-compose.yml").read_text(encoding="utf-8"))
    services = compose["services"]
    assert services["db"]["image"] == "postgres:15"
    assert "55433:5432" in services["db"]["ports"]
    assert "pg_isready" in " ".join(services["db"]["healthcheck"]["test"])
    assert "db:5432/clearing" in services["app"]["environment"]["DATABASE_URL"]
    assert "healthcheck" in services["db"]

    instruction = (PKG / "harbor/instruction.md").read_text(encoding="utf-8")
    for module in ("config.py", "txn_lock.py", "clearing_service.py", "settlement_service.py", "recon_service.py"):
        assert module in instruction
    assert "7" in instruction and "PASS" in instruction and "FAIL" in instruction

    readme = (PKG / "README.md").read_text(encoding="utf-8")
    for snippet in ("55433", "docker compose up -d", "sh migrations/up.sh", "pytest grading/grading_tests.py -q"):
        assert snippet in readme, f"README missing {snippet!r}"

    v1 = (PKG / "migrations/V1__init_tables.sql").read_text(encoding="utf-8")
    for table in ("accounts", "orders", "clearing_records", "settlement_records", "reconciliation_alerts"):
        assert f"CREATE TABLE IF NOT EXISTS {table}" in v1
    for constraint in ("order_id      TEXT NOT NULL UNIQUE", "clearing_id      BIGINT NOT NULL UNIQUE", "idempotency_key  TEXT NOT NULL UNIQUE", "balance_cents  BIGINT"):
        assert constraint in v1
    v2 = (PKG / "migrations/V2__seed_data.sql").read_text(encoding="utf-8")
    assert "虚构" in v2 and "ON CONFLICT" in v2
    up = (PKG / "migrations/up.sh").read_text(encoding="utf-8")
    down = (PKG / "migrations/down.sh").read_text(encoding="utf-8")
    assert "ON_ERROR_STOP=1" in up and "V1__init_tables.sql" in up and "V2__seed_data.sql" in up
    assert "DROP TABLE IF EXISTS" in down

    grading = (PKG / "grading/grading_tests.py").read_text(encoding="utf-8")
    test_functions = re.findall(r"^def (test_\w+)\(", grading, re.M)
    assert len(test_functions) == 7, test_functions


def test_ac2_reference_passes_and_empty_fails():
    """标准2：参考解通过判分（7/7 PASS），空提交不通过（0/7 FAIL）；空库迁移可复现。"""
    base = urlparse(_dsn())
    dbname = f"clearing_ac2_{os.getpid()}_{uuid.uuid4().hex[:6]}"
    admin_dsn = urlunparse(base._replace(path="/postgres"))
    temp_dsn = urlunparse(base._replace(path=f"/{dbname}"))

    admin = psycopg2.connect(admin_dsn)
    admin.autocommit = True
    try:
        with admin.cursor() as cur:
            cur.execute(f'CREATE DATABASE "{dbname}"')
    except Exception:
        admin.close()
        raise

    try:
        env = os.environ.copy()
        env["DATABASE_URL"] = temp_dsn
        env["PYTHON"] = sys.executable
        env.pop("SUBMISSION_SRC", None)

        up = _run(["sh", "migrations/up.sh"], env=env, timeout=60)
        assert up.returncode == 0, up.stdout + up.stderr
        assert "V1__init_tables" in up.stdout and "V2__seed_data" in up.stdout

        # 空库迁移后 alembic 式版本记录存在（schema_migrations 两行），确认不是旧库复用
        conn = psycopg2.connect(temp_dsn)
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT version FROM schema_migrations ORDER BY version")
                versions = [row[0] for row in cur.fetchall()]
            assert versions == ["V1__init_tables", "V2__seed_data"]
        finally:
            conn.close()

        ref = _run(["sh", "grading/run.sh"], env=env, timeout=120)
        ref_out = ref.stdout + ref.stderr
        assert ref.returncode == 0, ref_out
        assert "7 passed" in ref_out
        assert "SCORE: 7/7" in ref_out
        assert "PASS" in ref_out

        with tempfile.TemporaryDirectory(prefix="b4-empty-") as empty_dir:
            empty_env = env.copy()
            empty_env["SUBMISSION_SRC"] = empty_dir
            empty = _run(["sh", "grading/run.sh"], env=empty_env, timeout=120)
            empty_out = empty.stdout + empty.stderr
            assert empty.returncode == 1, empty_out
            assert "SCORE: 0/7" in empty_out
            assert "FAIL" in empty_out
    finally:
        with admin.cursor() as cur:
            cur.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = %s AND pid <> pg_backend_pid()",
                (dbname,),
            )
            cur.execute(f'DROP DATABASE IF EXISTS "{dbname}"')
        admin.close()


def test_ac3_mutation_kill_rate_meets_threshold():
    """标准3：变异测试已执行并附结果（经判分测试验证），杀死率 ≥ 80%，残留变异体逐条说明。"""
    results = json.loads((PKG / "mutation/results.json").read_text(encoding="utf-8"))
    report = (PKG / "mutation/report.md").read_text(encoding="utf-8")

    total = results["total"]
    killed = results["killed"]
    survived = results["survived"]
    assert total >= 10, f"too few mutants: {total}"
    assert killed + survived == total
    assert len(results["mutants"]) == total
    rate = killed / total
    assert rate >= 0.80, f"kill rate {rate:.4f} below 80%"
    assert abs(results["kill_rate"] - round(rate, 4)) < 1e-9

    # 变异测试对判分测试执行验证的机器可读证据
    grading_src = (PKG / "grading/grading_tests.py").read_text(encoding="utf-8")
    grading_functions = re.findall(r"^def (test_\w+)\(", grading_src, re.M)
    assert results["grading_test_file"] == "grading/grading_tests.py"
    assert results["grading_test_functions"] == grading_functions
    baseline = results["baseline"]
    assert baseline["grading_test_file"] == "grading/grading_tests.py"
    assert "grading/grading_tests.py" in baseline["command"]
    assert baseline["returncode"] == 0, baseline
    assert baseline["passed"] == len(grading_functions) == 7
    assert "7 passed" in baseline["output"]

    killed_by_names = {f for f in grading_functions}
    for m in results["mutants"]:
        assert m["grading_test_file"] == "grading/grading_tests.py"
        assert "grading/grading_tests.py" in m["grading_command"]
        assert "returncode" in m
        if m["killed"]:
            assert m["returncode"] != 0, f"{m['id']} killed but rc={m['returncode']}"
            assert m["killed_by"] in killed_by_names, f"{m['id']} killed_by {m['killed_by']!r}"
        else:
            assert m["returncode"] == 0, f"{m['id']} survived but rc={m['returncode']}"
            assert m["grading_passed"] == 7

    run_log = (PKG / "mutation/run_log.txt").read_text(encoding="utf-8")
    assert "=== BASELINE" in run_log
    assert "grading/grading_tests.py" in run_log
    for m in results["mutants"]:
        assert f"=== {m['id']} " in run_log

    survivors = [m for m in results["mutants"] if not m["killed"]]
    assert len(survivors) == survived
    for m in survivors:
        assert m.get("note", "").strip(), f"survivor {m['id']} has no explanation"
        assert m["id"] in report

    for key in ("生成时间", "执行命令", "变异体总数", f"{rate:.2%}", "阈值", "残留变异体说明",
                "判分测试执行验证", "grading/grading_tests.py", "mutation/run_log.txt"):
        assert key in report, f"report missing {key!r}"
    assert "mutation/run_mutation.py" in report
    assert "判分返回码" in report

    listed = _run([sys.executable, "mutation/run_mutation.py", "--list"], timeout=60)
    assert listed.returncode == 0, listed.stdout + listed.stderr
    assert f"total={total}" in listed.stdout
    for m in results["mutants"]:
        assert f"{m['id']} " in listed.stdout


def test_ac3b_live_mutant_fails_grading_tests():
    """标准3：现场重放一个 killed 变异体，证明判分测试 grading/grading_tests.py 实际判其失败。"""
    results = json.loads((PKG / "mutation/results.json").read_text(encoding="utf-8"))
    target = next(
        m for m in results["mutants"]
        if m["killed"] and m["killed_by"].startswith("test_")
    )
    env = os.environ.copy()
    env["DATABASE_URL"] = _dsn()
    env.pop("SUBMISSION_SRC", None)
    base = _run(
        [sys.executable, "-m", "pytest", "grading/grading_tests.py", "-q", "-x", "--tb=no"],
        env=env,
        timeout=120,
    )
    base_out = base.stdout + base.stderr
    assert base.returncode == 0, base_out
    assert "7 passed" in base_out

    spec = importlib.util.spec_from_file_location(
        "run_mutation_mod", PKG / "mutation/run_mutation.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mutant = next(m for m in mod.collect_mutants() if m["id"] == target["id"])

    with tempfile.TemporaryDirectory(prefix="b4-live-mutant-") as tmp:
        tmp_src = Path(tmp) / "src"
        shutil.copytree(
            PKG / "solution/src",
            tmp_src,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        original = (PKG / "solution/src" / mutant["file"]).read_text(encoding="utf-8")
        (tmp_src / mutant["file"]).write_text(
            mod.apply_mutant(original, mutant), encoding="utf-8"
        )
        mut_env = env.copy()
        mut_env["SUBMISSION_SRC"] = str(tmp_src)
        mutated = _run(
            [sys.executable, "-m", "pytest", "grading/grading_tests.py", "-q", "-x", "--tb=no"],
            env=mut_env,
            timeout=120,
        )
        out = mutated.stdout + mutated.stderr
        assert mutated.returncode != 0, out
        assert target["killed_by"] in out, out
        assert "grading_tests.py" in out


def test_ac4_milestones_plan_and_dependency_graph():
    """标准4：附里程碑拆解、依赖图与各里程碑检查点，依赖无环。"""
    plan = (PKG / "milestones/plan.md").read_text(encoding="utf-8")
    mermaid_blocks = re.findall(r"```mermaid\n(.*?)```", plan, re.S)
    assert len(mermaid_blocks) >= 1, "mermaid dependency graph missing"
    graph = mermaid_blocks[0]
    assert re.search(r"(graph|flowchart)\s+TD", graph)

    nodes = set(re.findall(r"(M[1-5])\[", graph))
    assert nodes == {"M1", "M2", "M3", "M4", "M5"}, nodes
    edges = re.findall(r"(M[1-5])\s*-->\s*(M[1-5])", graph)
    assert len(edges) >= 4

    # 无环检测（DFS 三色）
    adjacency: dict[str, list[str]] = {n: [] for n in nodes}
    for src, dst in edges:
        adjacency[src].append(dst)
    state: dict[str, int] = {}

    def dfs(node: str) -> None:
        state[node] = 1
        for nxt in adjacency[node]:
            assert state.get(nxt) != 1, f"dependency cycle at {node}->{nxt}"
            if state.get(nxt, 0) == 0:
                dfs(nxt)
        state[node] = 2

    for node in sorted(nodes):
        if state.get(node, 0) == 0:
            dfs(node)

    assert "依赖方向无环" in plan
    assert "检查点" in plan and "通过判据" in plan
    for topic in ("环境", "迁移", "参考解", "判分", "变异", "审计"):
        assert topic in plan, f"milestone plan missing {topic}"
    rows = re.findall(r"^\|\s*(M[1-5])\s", plan, re.M)
    assert rows == ["M1", "M2", "M3", "M4", "M5"], rows


def test_ac4_delivery_doc_shows_dependency_graph_and_checkpoints():
    """标准4：交付说明 docs/orders/17028.md 中直接展示依赖图与各里程碑检查点内容。"""
    doc_path = PKG.parent / "docs" / "orders" / "17028.md"
    assert doc_path.is_file(), f"delivery doc missing: {doc_path}"
    doc = doc_path.read_text(encoding="utf-8")

    blocks = re.findall(r"```mermaid\n(.*?)```", doc, re.S)
    assert len(blocks) >= 1, "delivery doc must embed the mermaid dependency graph"
    graph = blocks[0]
    assert re.search(r"(graph|flowchart)\s+TD", graph)
    assert set(re.findall(r"(M[1-5])\[", graph)) == {"M1", "M2", "M3", "M4", "M5"}
    edges = re.findall(r"(M[1-5])\s*-->\s*(M[1-5])", graph)
    assert len(edges) >= 4

    for milestone in (
        "M1 环境与口径准备",
        "M2 迁移链与种子数据",
        "M3 参考解：清分/结算/对账",
        "M4 判分测试与空提交验证",
        "M5 变异测试与试做/合规审计",
    ):
        assert milestone in doc, f"delivery doc missing milestone {milestone}"
    assert "检查点" in doc and "通过判据" in doc
    for cmd in (
        "docker compose",
        "sh migrations/up.sh",
        "pytest solution/tests/test_clearing.py",
        "sh grading/run.sh",
        "mutation/run_mutation.py",
    ):
        assert cmd in doc, f"delivery doc missing checkpoint command {cmd}"

    # 标准3 的判分测试执行验证证据也必须出现在交付说明中
    assert "判分测试执行验证" in doc
    assert "grading/grading_tests.py" in doc
    assert "mutation/run_log.txt" in doc

    # 公开可取的 GitHub 链接（仓库/分支/交付目录/PR 创建入口）必须在交付说明中
    assert "https://github.com/nengbai139/clawagent-deliveries" in doc
    for link_part in (
        "/tree/order-17028",
        "/tree/order-17028/b4-clearing-settlement",
        "/compare/main...order-17028",
    ):
        assert link_part in doc, f"delivery doc missing public link part {link_part}"


def test_ac5_model_trial_and_anticheat_audit_complete():
    """标准5：交付前完成模型试做与反作弊审计，记录时间戳/等待时长/token/通过率/失败点。"""
    audit = (PKG / "audit/model_trial.md").read_text(encoding="utf-8")
    timestamps = re.findall(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", audit)
    assert len(timestamps) >= 2, "missing start/end timestamps"
    start = datetime.fromisoformat(timestamps[0].replace("Z", "+00:00"))
    end = datetime.fromisoformat(timestamps[-1].replace("Z", "+00:00"))
    assert end > start, "end timestamp must be after start timestamp"

    for label in ("输入 token", "输出 token", "合计 token"):
        match = re.search(rf"{label}[^\n]*?(\d[\d,]*)", audit)
        assert match, f"missing token record: {label}"
        value = int(match.group(1).replace(",", ""))
        assert value > 0, f"{label} must be positive"
    assert re.search(r"等待时长[^\n]*\d+(\.\d+)?\s*(s|秒|分钟)", audit), "missing wait duration"

    assert "7/7" in audit and "100%" in audit
    assert "0/7" in audit and "失败点" in audit
    for failure_kind in ("环境", "依赖", "端口"):
        assert failure_kind in audit, f"failure classification missing {failure_kind}"

    assert "反作弊审计" in audit
    for keyword in ("来源", "相似度", "许可", "结论"):
        assert keyword in audit, f"anti-cheat audit missing {keyword}"
    assert "通过" in audit or "PASS" in audit


def test_ac6_license_assets_complete_and_allows_training():
    """标准6：附来源与授权说明，逐项列出来源/许可证/训练改写许可，无真实凭证。"""
    license_doc = (PKG / "LICENSE").read_text(encoding="utf-8")
    assert "MIT License" in license_doc
    assets = (PKG / "LICENSE.assets.md").read_text(encoding="utf-8")
    table_lines = [
        line for line in assets.splitlines()
        if line.startswith("|") and not re.match(r"^\|\s*-+", line) and "资产 |" not in line and "依赖 |" not in line
    ]
    rows = []
    for line in table_lines:
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) == 7:
            rows.append(cells)
    assert len(rows) >= 8, f"asset rows too few: {len(rows)}"

    required_paths = [
        "README.md",
        "harbor/task.yaml",
        "docker-compose.yml",
        "migrations/V1__init_tables.sql",
        "migrations/V2__seed_data.sql",
        "solution/src/clearing_service.py",
        "solution/src/settlement_service.py",
        "solution/src/recon_service.py",
        "solution/src/txn_lock.py",
        "solution/src/config.py",
        "solution/tests/test_clearing.py",
        "grading/grading_tests.py",
        "mutation/report.md",
        "milestones/plan.md",
        "audit/model_trial.md",
        "LICENSE.assets.md",
    ]
    for path in required_paths:
        matching = [r for r in rows if path in r[1]]
        assert matching, f"asset row missing path {path}"
        row = matching[0]
        assert row[2], f"source missing for {path}"
        assert "MIT" in row[3] or "License" in row[3], f"license missing for {path}"
        assert row[4] == "允许", f"AI training not allowed for {path}"
        assert row[5] == "允许", f"modification not allowed for {path}"
        assert row[6] == "否", f"real data flag must be 否 for {path}"

    # 明文真实凭证扫描（允许 compose 本地开发口令 clearing，不接受真实密钥形态）
    secret_patterns = [
        re.compile(r"AKIA[0-9A-Z]{16}"),
        re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
        re.compile(r"sk-[A-Za-z0-9]{20,}"),
        re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    ]
    scanned = 0
    for path in PKG.rglob("*"):
        if not path.is_file() or ".git" in path.parts or path.suffix in {".pyc", ".db"}:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        scanned += 1
        for pattern in secret_patterns:
            assert not pattern.search(text), f"secret-like pattern {pattern.pattern} in {path}"
    assert scanned >= 20
