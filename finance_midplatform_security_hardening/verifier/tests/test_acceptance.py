"""Harbor 任务环境六条验收标准的 pytest 验收测试。"""
from __future__ import annotations

import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

PROJECT_DIR = pathlib.Path(__file__).resolve().parents[2]
VERIFIER_DIR = PROJECT_DIR / "verifier"
CHECKS = ("functional_check", "security_check", "migration_check", "concurrency_check")


def _env() -> dict:
    env = os.environ.copy()
    env.setdefault("PYTHON_BIN", sys.executable)
    return env


def _run(cmd: list[str], cwd: pathlib.Path = PROJECT_DIR) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, env=_env(), timeout=180)


def _run_verifier(solution: str | None = None, cwd: pathlib.Path = PROJECT_DIR) -> subprocess.CompletedProcess:
    cmd = ["bash", "verifier/run.sh"]
    if solution is not None:
        cmd += ["--solution", solution]
    return _run(cmd, cwd=cwd)


def _assert_all_checks(output: str, status: str) -> None:
    for name in CHECKS:
        assert f"{name}: {status}" in output, (name, status, output)


# ------------------------- 验收标准 1 -------------------------


def test_harbor_environment_layout_complete():
    required = [
        "TASK.md",
        "SOURCES.md",
        "workspace/app.py",
        "workspace/insecure_utils.py",
        "workspace/schema.sql",
        "workspace/seed_data.sql",
        "workspace/seed.py",
        "workspace/migrations/up.sql",
        "workspace/migrations/down.sql",
        "reference_solution/app.py",
        "reference_solution/secure_lib.py",
        "reference_solution/migrations/up.sql",
        "reference_solution/migrations/down.sql",
        "migration/up.sql",
        "migration/down.sql",
        "verifier/run.sh",
        "verifier/requirements.txt",
        "verifier/check_sources.py",
        "verifier/mutation_test.py",
        "verifier/mutation_report.txt",
        "verifier/checks/functional_check.py",
        "verifier/checks/security_check.py",
        "verifier/checks/migration_check.py",
        "verifier/checks/concurrency_check.py",
        "milestones/plan.md",
        "milestones/deps.mmd",
        "milestones/check_milestone.py",
        "audit/model_trial_log.md",
        "audit/anti_cheat_audit.md",
    ]
    for rel in required:
        path = PROJECT_DIR / rel
        assert path.is_file(), f"缺少交付文件: {rel}"
        assert path.stat().st_size > 0, f"交付文件为空: {rel}"
    task = (PROJECT_DIR / "TASK.md").read_text(encoding="utf-8")
    for keyword in ("判分", "验收标准", "数据种子", "FIN_BCRYPT_ROUNDS", "reference_solution/"):
        assert keyword in task, f"TASK.md 缺少关键说明: {keyword}"
    for name in ("up.sql", "down.sql"):
        assert (PROJECT_DIR / "migration" / name).read_bytes() == (
            PROJECT_DIR / "reference_solution" / "migrations" / name
        ).read_bytes()


def test_bcrypt_rounds_config_carrier_not_hardcoded(monkeypatch):
    import ast
    import importlib.util

    secure_lib_path = PROJECT_DIR / "reference_solution" / "secure_lib.py"
    source = secure_lib_path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    assert 'os.environ.get("FIN_BCRYPT_ROUNDS"' in source
    gensalt_calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "gensalt"
    ]
    assert len(gensalt_calls) == 1
    rounds_kw = [kw for kw in gensalt_calls[0].keywords if kw.arg == "rounds"]
    assert len(rounds_kw) == 1
    assert isinstance(rounds_kw[0].value, ast.Call), "gensalt(rounds=...) 必须是调用参数载体而非硬编码常量"
    assert not isinstance(rounds_kw[0].value, ast.Constant)

    spec = importlib.util.spec_from_file_location("ref_secure_lib_cfg", secure_lib_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    monkeypatch.setenv("FIN_BCRYPT_ROUNDS", "10")
    assert module.hash_secret("cfg-test-secret").startswith("$2b$10$")
    monkeypatch.setenv("FIN_BCRYPT_ROUNDS", "11")
    assert module.hash_secret("cfg-test-secret").startswith("$2b$11$")
    monkeypatch.delenv("FIN_BCRYPT_ROUNDS", raising=False)
    assert module.hash_secret("cfg-test-secret").startswith("$2b$12$")
    monkeypatch.setenv("FIN_BCRYPT_ROUNDS", "99")
    try:
        module.hash_secret("cfg-test-secret")
        raise AssertionError("FIN_BCRYPT_ROUNDS 越界应抛 ValueError")
    except ValueError:
        pass


def test_harbor_environment_reproducible_in_fresh_copy():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="finharbor-copy-"))
    try:
        dest = tmp / "project"
        shutil.copytree(
            PROJECT_DIR,
            dest,
            ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "*.pyc", "*.db"),
        )
        proc = _run_verifier("reference_solution/", cwd=dest)
        assert proc.returncode == 0, proc.stdout + proc.stderr
        _assert_all_checks(proc.stdout, "PASS")
        assert "OVERALL: PASS" in proc.stdout
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ------------------------- 验收标准 2 -------------------------


def test_reference_solution_passes_all_checks():
    proc = _run_verifier("reference_solution/")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    _assert_all_checks(proc.stdout, "PASS")
    assert "OVERALL: PASS" in proc.stdout


def test_empty_submission_fails_all_checks():
    empty = pathlib.Path(tempfile.mkdtemp(prefix="finempty-"))
    try:
        proc = _run_verifier(str(empty))
        assert proc.returncode != 0, proc.stdout
        _assert_all_checks(proc.stdout, "FAIL")
        assert "OVERALL: FAIL" in proc.stdout
    finally:
        shutil.rmtree(empty, ignore_errors=True)


def test_workspace_baseline_fails():
    proc = _run_verifier()
    assert proc.returncode != 0, proc.stdout
    _assert_all_checks(proc.stdout, "FAIL")
    assert "OVERALL: FAIL" in proc.stdout
    assert "sql_injection" in proc.stdout
    assert "hash_secret_not_bcrypt" in proc.stdout


# ------------------------- 验收标准 3 -------------------------


def test_mutation_report_meets_threshold():
    report = VERIFIER_DIR / "mutation_report.txt"
    assert report.is_file()
    text = report.read_text(encoding="utf-8")
    assert "target: verifier/checks/security_check.py" in text
    total = int(re.search(r"mutants_total:\s*(\d+)", text).group(1))
    killed = int(re.search(r"mutants_killed:\s*(\d+)", text).group(1))
    survived = int(re.search(r"mutants_survived:\s*(\d+)", text).group(1))
    errors = int(re.search(r"mutants_error:\s*(\d+)", text).group(1))
    rate = float(re.search(r"survival_rate:\s*([\d.]+)%", text).group(1))
    assert total >= 10
    assert killed + survived + errors == total
    assert errors == 0
    assert survived / total * 100.0 == rate or abs(survived / total * 100.0 - rate) < 0.01
    assert rate <= 30.0
    assert "result: PASS" in text
    mutant_lines = [line for line in text.splitlines() if re.match(r"^- M\d+ ", line)]
    assert len(mutant_lines) == total
    assert all(" KILLED " in line for line in mutant_lines)


def test_mutation_runner_and_report_consistent():
    runner = VERIFIER_DIR / "mutation_test.py"
    report = VERIFIER_DIR / "mutation_report.txt"
    assert runner.is_file() and report.is_file()
    runner_src = runner.read_text(encoding="utf-8")
    assert "verifier/checks/security_check.py" in runner_src
    assert "test_security_rules.py" in runner_src
    text = report.read_text(encoding="utf-8")
    assert "generated_at: " in text
    assert "threshold: 30.00%" in text


# ------------------------- 验收标准 4 -------------------------


def test_milestones_plan_has_five_milestones_and_checkpoints():
    plan = (PROJECT_DIR / "milestones" / "plan.md").read_text(encoding="utf-8")
    found = re.findall(r"^## 里程碑 (M\d+)：", plan, flags=re.MULTILINE)
    assert found == ["M1", "M2", "M3", "M4", "M5"], found
    commands = re.findall(r"^- 检查点命令：`python3 milestones/check_milestone\.py (M\d)`$", plan, flags=re.MULTILINE)
    assert commands == ["M1", "M2", "M3", "M4", "M5"], commands


def test_dependency_graph_has_eight_nodes_mapping_to_project_paths():
    graph = (PROJECT_DIR / "milestones" / "deps.mmd").read_text(encoding="utf-8")
    assert "flowchart TB" in graph
    nodes = re.findall(r"^\s+(N\d+)\[", graph, flags=re.MULTILINE)
    assert nodes == [f"N{i}" for i in range(1, 9)], nodes
    edges = re.findall(r"^\s+(N\d+)\s+-->\s+(N\d+)\s*$", graph, flags=re.MULTILINE)
    assert len(edges) >= 7, edges
    plan = (PROJECT_DIR / "milestones" / "plan.md").read_text(encoding="utf-8")
    for node in nodes:
        assert f"| {node} |" in plan, f"plan.md 缺少节点 {node} 的路径映射"
    mapped_paths = re.findall(r"`([^`]+\.[A-Za-z0-9]+)`", plan)
    assert mapped_paths
    for rel in mapped_paths:
        assert (PROJECT_DIR / rel).is_file(), f"依赖图节点映射的文件不存在: {rel}"


def test_milestone_checkpoints_execute_successfully():
    for milestone in ("M1", "M2", "M3", "M4", "M5"):
        proc = _run([sys.executable, "milestones/check_milestone.py", milestone])
        assert proc.returncode == 0, f"{milestone}: {proc.stdout}{proc.stderr}"
        assert f"{milestone}: PASS" in proc.stdout


# ------------------------- 验收标准 5 -------------------------


def test_audit_model_trial_record_present_and_complete():
    path = PROJECT_DIR / "audit" / "model_trial_log.md"
    assert path.is_file()
    text = path.read_text(encoding="utf-8")
    assert re.search(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", text)
    for keyword in ("提示词摘要", "候选输出", "判分结果", "等待时长", "token 记录", "OVERALL: PASS", "EXIT=0"):
        assert keyword in text, f"model_trial_log.md 缺少: {keyword}"


def test_audit_anti_cheat_table_present():
    path = PROJECT_DIR / "audit" / "anti_cheat_audit.md"
    assert path.is_file()
    text = path.read_text(encoding="utf-8")
    assert "| # | 审计项 |" in text
    assert re.search(r"^\|[\s:|-]+\|$", text, flags=re.MULTILINE)
    data_rows = [line for line in text.splitlines() if re.match(r"^\|\s*\d+\s*\|", line)]
    assert len(data_rows) >= 10, len(data_rows)
    for keyword in ("空提交", "缺陷基线", "变异", "来源", "网络"):
        assert keyword in text, f"anti_cheat_audit.md 缺少审计项: {keyword}"


# ------------------------- 验收标准 6 -------------------------


def test_sources_manifest_complete_and_compliant():
    proc = _run([sys.executable, "verifier/check_sources.py"])
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "check_sources: PASS" in proc.stdout
    sources = (PROJECT_DIR / "SOURCES.md").read_text(encoding="utf-8")
    rows = [
        line
        for line in sources.splitlines()
        if line.startswith("| `") and "原创（本单自建" in line
    ]
    assert len(rows) >= 30, len(rows)
    for row in rows:
        cells = [c.strip() for c in row.strip("|").split("|")]
        assert len(cells) == 5
        assert cells[2] in {"MIT", "Apache-2.0", "BSD-3-Clause", "CC0-1.0", "PSF-2.0", "Project-Internal"}
        assert cells[3] == "是" and cells[4] == "是"
        listed = cells[0].strip("`")
        assert (PROJECT_DIR / listed).is_file(), f"SOURCES.md 列出的文件不存在: {listed}"


def test_check_sources_detects_unlisted_file_and_returns_nonzero():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="finsrc-"))
    try:
        (tmp / "SOURCES.md").write_text(
            "# SOURCES\n\n| 文件 | 来源 | 许可证 | 允许训练 | 允许改写 |\n| --- | --- | --- | --- | --- |\n",
            encoding="utf-8",
        )
        (tmp / "stray.txt").write_text("unlisted\n", encoding="utf-8")
        proc = _run([sys.executable, "verifier/check_sources.py", "--project", str(tmp)])
        assert proc.returncode != 0
        assert "check_sources: FAIL" in proc.stdout
        assert "unlisted_file: stray.txt" in proc.stdout
    finally:
        shutil.rmtree(tmp, ignore_errors=True)