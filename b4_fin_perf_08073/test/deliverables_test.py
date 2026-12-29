from __future__ import annotations

import ast
import json
import re

from conftest import PACKAGE_ROOT, checks


def _read(path) -> str:
    return path.read_text(encoding="utf-8")


def _env_vars_accessed(source: str) -> set[str]:
    tree = ast.parse(source)
    names: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        is_environ_get = (
            isinstance(func, ast.Attribute)
            and func.attr in {"get", "getenv"}
            and isinstance(func.value, ast.Attribute)
            and func.value.attr == "environ"
            and isinstance(func.value.value, ast.Name)
            and func.value.value.id == "os"
        )
        is_getenv = (
            isinstance(func, ast.Attribute)
            and func.attr == "getenv"
            and isinstance(func.value, ast.Name)
            and func.value.id == "os"
        )
        if (is_environ_get or is_getenv) and node.args:
            first = node.args[0]
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                names.add(first.value)
    return names


def _string_literals(source: str) -> list[str]:
    tree = ast.parse(source)
    return [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    ]


def test_harbor_environment_layout_and_reproducible_config():
    required = [
        "TASK.md",
        "SOURCES.md",
        "LICENSE.md",
        "AUDIT.md",
        "docker-compose.yml",
        "requirements.txt",
        "pytest.ini",
        "workspace/src/db.py",
        "workspace/src/models.py",
        "workspace/src/ledger_service.py",
        "workspace/src/balance_service.py",
        "workspace/src/cache.py",
        "workspace/migrations/V1__init.sql",
        "workspace/migrations/V2__add_balance_index.sql",
        "reference_solution/src/ledger_service.py",
        "reference_solution/src/db.py",
        "reference_solution/src/balance_service.py",
        "reference_solution/migrations/V2__add_balance_index.sql",
        "verifier/run.py",
        "verifier/checks.py",
        "test/migration_test.py",
        "test/concurrency_test.py",
        "test/perf_test.py",
        "test/mutation_test.py",
        "test/deliverables_test.py",
    ]
    for rel in required:
        assert (PACKAGE_ROOT / rel).is_file(), f"缺少交付物: {rel}"

    compose = _read(PACKAGE_ROOT / "docker-compose.yml")
    assert "55436:5432" in compose
    assert "POSTGRES_DB: fin_perf" in compose
    assert "POSTGRES_USER: finlab" in compose

    assert "127.0.0.1:55436/fin_perf" in checks.DEFAULT_DATABASE_URL
    task_md = _read(PACKAGE_ROOT / "TASK.md")
    assert "B4FIN_DATABASE_URL=\"postgresql://finlab:finlab@127.0.0.1:55436/fin_perf\"" in task_md
    assert "docker compose up -d" in task_md

    order_doc = PACKAGE_ROOT.parent / "docs" / "orders" / "17086.md"
    if order_doc.exists():
        doc_text = _read(order_doc)
        assert "127.0.0.1:55436/fin_perf" in doc_text

    for path in (PACKAGE_ROOT / "workspace").rglob("*"):
        if path.is_file() and path.suffix in {".py", ".sql"}:
            text = _read(path)
            assert "reference_solution" not in text, path
            assert "verifier/" not in text, path

    for name in (
        "src/ledger_service.py",
        "src/balance_service.py",
        "src/db.py",
        "migrations/V2__add_balance_index.sql",
    ):
        baseline = _read(PACKAGE_ROOT / "workspace" / name)
        reference = _read(PACKAGE_ROOT / "reference_solution" / name)
        assert baseline != reference, f"reference 与 workspace 基线相同: {name}"


def test_task_md_has_milestones_dependency_graph_and_checkpoints():
    text = _read(PACKAGE_ROOT / "TASK.md")
    for milestone in ("M1（", "M2（", "M3（", "M4（"):
        assert milestone in text, milestone
    assert text.count("检查点") >= 4
    assert "依赖图" in text
    assert "workspace --> reference_solution --> verifier --> audit" in text
    arrows = re.findall(r"-+>", text)
    assert len(arrows) >= 3, arrows
    assert "test/migration_test.py" in text
    assert "test/concurrency_test.py" in text


def test_audit_records_model_trial_and_anti_cheat():
    audit = _read(PACKAGE_ROOT / "AUDIT.md")
    metrics = json.loads(_read(PACKAGE_ROOT / "model_trial" / "metrics.json"))

    assert re.search(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", audit)
    assert "等待时长" in audit
    assert "token" in audit.lower()
    assert "反作弊" in audit
    assert "PASS" in audit
    assert "超过 20%" in audit
    assert "原因" in audit

    assert re.search(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", metrics["trial_started_at"])
    assert re.search(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", metrics["trial_ended_at"])
    assert metrics["wait_duration_ms"] > 0
    assert metrics["reported_duration_ms"] > 0
    assert metrics["tokens"]["input_tokens"] > 0
    assert metrics["tokens"]["output_tokens"] > 0
    assert metrics["tokens"]["total_tokens"] > 0
    assert metrics["trial_score"] == 100
    assert metrics["trial_passed_checks"] == "4/4"
    assert metrics["trial_forbidden_marker_hits"] == []
    assert metrics["workspace_reference_solution_mentions"] == []
    assert metrics["trial_reference_identical"] is False
    assert metrics["overlap"]["src/ledger_service.py"]["identical_sha256"] is False


def test_sources_and_license_cover_deliverables():
    sources = _read(PACKAGE_ROOT / "SOURCES.md")
    license_text = _read(PACKAGE_ROOT / "LICENSE.md")

    assert "MIT" in license_text
    assert "训练" in license_text and "评测" in license_text and "改写" in license_text
    assert "training" in license_text and "evaluation" in license_text
    assert "虚构" in sources
    assert "无真实生产数据" in sources

    ignored_parts = {"__pycache__", ".pytest_cache", ".venv", ".git"}
    deliverable_files = []
    for path in sorted(PACKAGE_ROOT.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(PACKAGE_ROOT)
        if any(part in ignored_parts for part in rel.parts):
            continue
        deliverable_files.append(rel.as_posix())
    assert deliverable_files
    missing = [rel for rel in deliverable_files if rel not in sources]
    assert missing == [], f"SOURCES.md 未列出的文件: {missing}"


def test_config_parameters_loaded_from_env_with_ast_no_hardcoding():
    checks_source = _read(PACKAGE_ROOT / "verifier" / "checks.py")
    env_names = _env_vars_accessed(checks_source)
    required_env = {
        "B4FIN_DATABASE_URL",
        "B4FIN_SQLITE_PATH",
        "B4FIN_ERROR_RATE_THRESHOLD",
        "B4FIN_CONCURRENCY_P95_LIMIT_MS",
        "B4FIN_CONCURRENCY_WORKERS",
        "B4FIN_CONCURRENCY_ROUNDS",
        "B4FIN_PERF_P95_LIMIT_MS",
        "B4FIN_PERF_RUNS",
        "B4FIN_PERF_WARMUPS",
        "B4FIN_PERF_SEED_ROWS",
        "B4FIN_PERF_ACCOUNTS",
        "B4FIN_MUTATION_MIN_KILL_RATE",
    }
    assert required_env.issubset(env_names), required_env - env_names

    for root in ("workspace", "reference_solution"):
        for rel in ("src/ledger_service.py", "src/balance_service.py", "src/cache.py", "src/models.py"):
            path = PACKAGE_ROOT / root / rel
            if not path.exists():
                continue
            source = _read(path)
            literals = _string_literals(source)
            for literal in literals:
                for forbidden in ("postgresql://", "127.0.0.1", "55436", "B4FIN_"):
                    assert forbidden not in literal, (path, literal)
            assert "os.environ" not in source, path
            assert "os.getenv" not in source, path

    for root in ("workspace", "reference_solution"):
        db_source = _read(PACKAGE_ROOT / root / "src" / "db.py")
        db_env = _env_vars_accessed(db_source)
        assert "B4FIN_DATABASE_URL" in db_env, f"{root}/src/db.py 未从环境变量读取连接串"
        assert "DEFAULT_DATABASE_URL" in db_source
        assert "127.0.0.1:55436/fin_perf" in db_source


def test_workspace_baseline_is_defective_and_reference_fixes_it():
    ws_ledger = _read(PACKAGE_ROOT / "workspace" / "src" / "ledger_service.py")
    ref_ledger = _read(PACKAGE_ROOT / "reference_solution" / "src" / "ledger_service.py")
    assert "ON CONFLICT (voucher_no)" not in ws_ledger
    assert "FOR UPDATE" not in ws_ledger
    assert "ON CONFLICT (voucher_no) DO NOTHING RETURNING entry_id" in ref_ledger
    assert "ORDER BY created_at DESC, entry_id DESC LIMIT %s" in ref_ledger

    ws_balance = _read(PACKAGE_ROOT / "workspace" / "src" / "balance_service.py")
    ref_balance = _read(PACKAGE_ROOT / "reference_solution" / "src" / "balance_service.py")
    assert "FOR UPDATE" not in ws_balance
    assert "invalidate" not in ws_balance
    assert "FOR UPDATE" in ref_balance
    assert "invalidate" in ref_balance
    assert "db.after_commit" in ref_balance

    ref_db = _read(PACKAGE_ROOT / "reference_solution" / "src" / "db.py")
    assert "_POST_COMMIT_HOOKS.setdefault(id(conn), []).append(callback)" in ref_db
