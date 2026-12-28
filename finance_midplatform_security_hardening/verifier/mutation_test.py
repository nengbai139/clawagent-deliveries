"""确定性变异测试运行器（针对 verifier/checks/security_check.py）。

做法：把项目复制到临时目录 → 对 security_check.py 做单点文本变异 →
运行 verifier/tests/test_security_rules.py；任一测试失败即视为该变异被杀死。
结果写入 verifier/mutation_report.txt（人类可读 + 机器可解析字段）。
"""
from __future__ import annotations

import datetime as _dt
import pathlib
import shutil
import subprocess
import sys
import tempfile

VERIFIER_DIR = pathlib.Path(__file__).resolve().parent
PROJECT_DIR = VERIFIER_DIR.parent
TARGET_REL = "verifier/checks/security_check.py"
REPORT_PATH = VERIFIER_DIR / "mutation_report.txt"
TEST_REL = "verifier/tests/test_security_rules.py"
SURVIVAL_THRESHOLD_PCT = 30.0

MUTANTS = [
    (
        "M01",
        "禁用 check_sql_concatenation（提前 return []）",
        'def check_sql_concatenation(solution_dir: pathlib.Path) -> list[str]:\n    violations: list[str] = []',
        'def check_sql_concatenation(solution_dir: pathlib.Path) -> list[str]:\n    return []\n    violations: list[str] = []',
    ),
    (
        "M02",
        "SQL_KEYWORDS 清空（拼接关键字检测失效）",
        'SQL_KEYWORDS = ("SELECT ", "INSERT ", "UPDATE ", "DELETE ", "WHERE ", "FROM ")',
        "SQL_KEYWORDS = ()",
    ),
    (
        "M03",
        "禁用 build_where_clause 拼接规则",
        'if isinstance(node, ast.FunctionDef) and node.name in ("build_where_clause", "build_query", "build_sql"):',
        "if False:",
    ),
    (
        "M04",
        "禁用 check_hash_secret_bcrypt（提前 return []）",
        'def check_hash_secret_bcrypt(solution_dir: pathlib.Path) -> list[str]:\n    violations: list[str] = []',
        'def check_hash_secret_bcrypt(solution_dir: pathlib.Path) -> list[str]:\n    return []\n    violations: list[str] = []',
    ),
    (
        "M05",
        "hash_secret 判定恒为通过",
        "if uses_hashlib or not uses_bcrypt:",
        "if False:",
    ),
    (
        "M06",
        "明文会话令牌静态判定恒为通过",
        'if "token" in columns and "token_hash" not in columns:',
        "if False:",
    ),
    (
        "M07",
        "SQL 注入探针判定恒为通过",
        "if isinstance(result, dict) and result:",
        "if False:",
    ),
    (
        "M08",
        "审计列缺失判定恒为空",
        'missing = [c for c in ("created_by", "ip_hash", "action") if c not in cols]',
        "missing = []",
    ),
    (
        "M09",
        "sessions 缺 token_hash 列判定恒为通过",
        'if "token_hash" not in cols:',
        "if False:",
    ),
    (
        "M10",
        "禁用 check_runtime_amount_validation（提前 return []）",
        'def check_runtime_amount_validation(workspace_dir: pathlib.Path, solution_dir: pathlib.Path) -> list[str]:\n    try:',
        'def check_runtime_amount_validation(workspace_dir: pathlib.Path, solution_dir: pathlib.Path) -> list[str]:\n    return []\n    try:',
    ),
    (
        "M11",
        "run_security_check 漏掉运行时 SQL 注入检查",
        "    violations += check_runtime_sql_injection(workspace_dir, solution_dir)",
        "    # violations += check_runtime_sql_injection(workspace_dir, solution_dir)",
    ),
    (
        "M12",
        "静态扫描 _iter_python 不产出任何文件",
        "def _iter_python(solution_dir: pathlib.Path):\n    if not solution_dir.is_dir():\n        return",
        "def _iter_python(solution_dir: pathlib.Path):\n    return",
    ),
]


def _copy_project(dest: pathlib.Path) -> None:
    shutil.copytree(
        PROJECT_DIR,
        dest,
        ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "*.pyc", "*.db"),
    )


def _apply_mutant(target_file: pathlib.Path, old: str, new: str) -> str:
    text = target_file.read_text(encoding="utf-8")
    count = text.count(old)
    if count != 1:
        return f"REPLACEMENT_COUNT_{count}_EXPECTED_1"
    target_file.write_text(text.replace(old, new), encoding="utf-8")
    try:
        compile(target_file.read_text(encoding="utf-8"), str(target_file), "exec")
    except SyntaxError as exc:
        return f"SYNTAX_ERROR: {exc}"
    return ""


def run() -> int:
    sys.path.insert(0, str(PROJECT_DIR))
    baseline_cmd = [sys.executable, "-m", "pytest", TEST_REL, "-q", "-x", "--no-header", "-p", "no:cacheprovider"]
    baseline = subprocess.run(
        baseline_cmd,
        cwd=str(PROJECT_DIR),
        capture_output=True,
        text=True,
    )
    if baseline.returncode != 0:
        print("基线测试未通过，变异测试中止：")
        print(baseline.stdout)
        print(baseline.stderr)
        return 2

    results = []
    for mid, desc, old, new in MUTANTS:
        tmp = pathlib.Path(tempfile.mkdtemp(prefix=f"finmut-{mid}-"))
        try:
            work = tmp / "project"
            _copy_project(work)
            target = work / TARGET_REL
            apply_err = _apply_mutant(target, old, new)
            if apply_err:
                results.append((mid, desc, "ERROR", apply_err))
                continue
            proc = subprocess.run(
                baseline_cmd,
                cwd=str(work),
                capture_output=True,
                text=True,
            )
            if proc.returncode != 0:
                failed_line = ""
                for line in (proc.stdout + "\n" + proc.stderr).splitlines():
                    if "FAILED" in line or line.startswith("E "):
                        failed_line = line.strip()
                        break
                results.append((mid, desc, "KILLED", failed_line or f"pytest_exit={proc.returncode}"))
            else:
                results.append((mid, desc, "SURVIVED", "pytest_exit=0"))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    total = len(results)
    killed = sum(1 for r in results if r[2] == "KILLED")
    survived = sum(1 for r in results if r[2] == "SURVIVED")
    errors = total - killed - survived
    survival_rate = (survived / total * 100.0) if total else 100.0
    overall = "PASS" if (errors == 0 and survival_rate <= SURVIVAL_THRESHOLD_PCT) else "FAIL"

    lines = [
        "# Mutation testing report",
        f"target: {TARGET_REL}",
        "tool: verifier/mutation_test.py (deterministic substring-mutation runner; equivalent semantics to mutmut: mutate source -> run tests -> non-zero exit = killed)",
        f"test_command: python -m pytest {TEST_REL} -q -x",
        f"generated_at: {_dt.datetime.now(_dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}",
        f"mutants_total: {total}",
        f"mutants_killed: {killed}",
        f"mutants_survived: {survived}",
        f"mutants_error: {errors}",
        f"survival_rate: {survival_rate:.2f}%",
        f"threshold: {SURVIVAL_THRESHOLD_PCT:.2f}%",
        f"result: {overall}",
        "",
        "## mutants",
    ]
    for mid, desc, status, detail in results:
        lines.append(f"- {mid} {status} | {desc} | {detail}")
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0 if overall == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(run())