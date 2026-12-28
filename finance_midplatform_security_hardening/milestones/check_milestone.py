"""里程碑检查点执行器：python3 milestones/check_milestone.py M1..M5

在 finance_midplatform_security_hardening/ 目录下运行；通过输出 `M<n>: PASS` 退出码 0。
"""
from __future__ import annotations

import importlib.util
import os
import pathlib
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile

PROJECT_DIR = pathlib.Path(__file__).resolve().parents[1]


def _check(cond: bool, message: str, violations: list[str]) -> None:
    if not cond:
        violations.append(message)


def _run(cmd: list[str], cwd: pathlib.Path) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env.setdefault("PYTHON_BIN", sys.executable)
    return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, env=env)


def check_m1() -> list[str]:
    violations: list[str] = []
    for rel in ("workspace/schema.sql", "workspace/seed_data.sql", "workspace/seed.py"):
        _check((PROJECT_DIR / rel).is_file(), f"缺少 {rel}", violations)
    if violations:
        return violations
    conn = sqlite3.connect(":memory:")
    try:
        conn.executescript((PROJECT_DIR / "workspace" / "schema.sql").read_text(encoding="utf-8"))
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        _check({"accounts", "ledger_entries", "sessions"}.issubset(tables), f"初始表缺失: {tables}", violations)
        conn.executescript((PROJECT_DIR / "workspace" / "seed_data.sql").read_text(encoding="utf-8"))
        accounts = conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]
        entries = conn.execute("SELECT COUNT(*) FROM ledger_entries").fetchone()[0]
        _check(accounts == 3, f"种子账户数应为 3，实际 {accounts}", violations)
        _check(entries == 2, f"种子流水数应为 2，实际 {entries}", violations)
    finally:
        conn.close()
    return violations


def check_m2() -> list[str]:
    violations: list[str] = []
    for rel in (
        "workspace/app.py",
        "workspace/insecure_utils.py",
        "workspace/migrations/up.sql",
        "workspace/migrations/down.sql",
    ):
        _check((PROJECT_DIR / rel).is_file(), f"缺少 {rel}", violations)
    if violations:
        return violations
    insecure_src = (PROJECT_DIR / "workspace" / "insecure_utils.py").read_text(encoding="utf-8")
    _check("hashlib.sha256" in insecure_src, "缺陷基线应在 insecure_utils.py 使用 hashlib.sha256", violations)
    app_src = (PROJECT_DIR / "workspace" / "app.py").read_text(encoding="utf-8")
    for name in ("def fetch_account", "def store_ledger_entry", "def create_session"):
        _check(name in app_src, f"workspace/app.py 缺少 {name}", violations)

    tmp = pathlib.Path(tempfile.mkdtemp(prefix="finms-"))
    try:
        db_path = tmp / "m2.db"
        conn = sqlite3.connect(str(db_path))
        try:
            conn.executescript((PROJECT_DIR / "workspace" / "schema.sql").read_text(encoding="utf-8"))
            conn.executescript((PROJECT_DIR / "workspace" / "migrations" / "up.sql").read_text(encoding="utf-8"))
            conn.executescript((PROJECT_DIR / "workspace" / "seed_data.sql").read_text(encoding="utf-8"))
            conn.commit()
        finally:
            conn.close()
        os.environ["FIN_DB_PATH"] = str(db_path)
        sys.path.insert(0, str(PROJECT_DIR / "workspace"))
        for mod in ("app", "insecure_utils"):
            sys.modules.pop(mod, None)
        spec = importlib.util.spec_from_file_location("app", PROJECT_DIR / "workspace" / "app.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules["app"] = module
        spec.loader.exec_module(module)
        result = module.fetch_account("ACC-001' OR '1'='1")
        _check(isinstance(result, dict) and bool(result), "workspace 基线应可被 SQL 注入命中（缺陷可复现）", violations)
    except Exception as exc:  # noqa: BLE001
        violations.append(f"缺陷基线执行失败: {type(exc).__name__}: {exc}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return violations


def check_m3() -> list[str]:
    violations: list[str] = []
    for rel in (
        "verifier/run.sh",
        "verifier/requirements.txt",
        "verifier/checks/functional_check.py",
        "verifier/checks/security_check.py",
        "verifier/checks/migration_check.py",
        "verifier/checks/concurrency_check.py",
    ):
        _check((PROJECT_DIR / rel).is_file(), f"缺少 {rel}", violations)
    if violations:
        return violations
    ref = _run(["bash", "verifier/run.sh", "--solution", "reference_solution/"], PROJECT_DIR)
    _check(ref.returncode == 0, f"参考解 run.sh 退出码应为 0，实际 {ref.returncode}", violations)
    _check("OVERALL: PASS" in ref.stdout, "参考解 run.sh 未输出 OVERALL: PASS", violations)
    for name in ("functional_check", "security_check", "migration_check", "concurrency_check"):
        _check(f"{name}: PASS" in ref.stdout, f"参考解 {name} 未 PASS", violations)
    empty = pathlib.Path(tempfile.mkdtemp(prefix="finempty-"))
    try:
        emp = _run(["bash", "verifier/run.sh", "--solution", str(empty)], PROJECT_DIR)
        _check(emp.returncode != 0, "空提交 run.sh 退出码应为非 0", violations)
        _check("OVERALL: FAIL" in emp.stdout, "空提交 run.sh 未输出 OVERALL: FAIL", violations)
    finally:
        shutil.rmtree(empty, ignore_errors=True)
    return violations


def check_m4() -> list[str]:
    violations: list[str] = []
    for rel in (
        "reference_solution/app.py",
        "reference_solution/secure_lib.py",
        "reference_solution/migrations/up.sql",
        "reference_solution/migrations/down.sql",
        "migration/up.sql",
        "migration/down.sql",
    ):
        _check((PROJECT_DIR / rel).is_file(), f"缺少 {rel}", violations)
    if violations:
        return violations
    for name in ("up.sql", "down.sql"):
        a = (PROJECT_DIR / "migration" / name).read_text(encoding="utf-8")
        b = (PROJECT_DIR / "reference_solution" / "migrations" / name).read_text(encoding="utf-8")
        _check(a == b, f"migration/{name} 与 reference_solution/migrations/{name} 不一致", violations)
    for check in ("security_check.py", "migration_check.py"):
        proc = _run(
            [
                sys.executable,
                f"verifier/checks/{check}",
                "--workspace",
                "workspace",
                "--solution",
                "reference_solution",
            ],
            PROJECT_DIR,
        )
        _check(proc.returncode == 0, f"参考解 {check} 失败: {proc.stdout.strip()} {proc.stderr.strip()}", violations)
    return violations


def check_m5() -> list[str]:
    violations: list[str] = []
    report = PROJECT_DIR / "verifier" / "mutation_report.txt"
    _check(report.is_file(), "缺少 verifier/mutation_report.txt", violations)
    if report.is_file():
        text = report.read_text(encoding="utf-8")
        m = re.search(r"survival_rate:\s*([\d.]+)%", text)
        _check(m is not None, "mutation_report 缺少 survival_rate", violations)
        if m:
            _check(float(m.group(1)) <= 30.0, f"变异存活率 {m.group(1)}% 超过 30%", violations)
        _check("result: PASS" in text, "mutation_report 的 result 应为 PASS", violations)
    for rel in ("audit/model_trial_log.md", "audit/anti_cheat_audit.md", "SOURCES.md", "TASK.md"):
        path = PROJECT_DIR / rel
        _check(path.is_file() and path.stat().st_size > 0, f"缺少或为空: {rel}", violations)
    trial = PROJECT_DIR / "audit" / "model_trial_log.md"
    if trial.is_file():
        body = trial.read_text(encoding="utf-8")
        _check(bool(re.search(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", body)), "模型试做记录缺少 UTC 时间戳", violations)
        _check("判分结果" in body or "OVERALL" in body, "模型试做记录缺少判分结果", violations)
    audit = PROJECT_DIR / "audit" / "anti_cheat_audit.md"
    if audit.is_file():
        body = audit.read_text(encoding="utf-8")
        _check(body.count("|") >= 8 and "---" in body, "反作弊审计表缺失/不完整", violations)
    proc = _run([sys.executable, "verifier/check_sources.py"], PROJECT_DIR)
    _check(proc.returncode == 0 and "check_sources: PASS" in proc.stdout, f"来源授权检查失败: {proc.stdout.strip()}", violations)
    return violations


CHECKS = {"M1": check_m1, "M2": check_m2, "M3": check_m3, "M4": check_m4, "M5": check_m5}


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or args[0] not in CHECKS:
        print("usage: python3 milestones/check_milestone.py M1|M2|M3|M4|M5")
        return 2
    milestone = args[0]
    violations = CHECKS[milestone]()
    if violations:
        print(f"{milestone}: FAIL")
        for item in violations:
            print(f"  - {item}")
        return 1
    print(f"{milestone}: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())