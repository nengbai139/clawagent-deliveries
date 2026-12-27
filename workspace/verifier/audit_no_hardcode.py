#!/usr/bin/env python3
"""配置载体与无硬编码审计（AST + 文本扫描）。

检查：
1. 后端端口/数据库连接/续费天数只来自 application*.yml 环境变量占位符或 @Value；
2. 前端 API 目标/端口只来自 Vite 环境变量；
3. verifier 的阈值/并发数/工作目录/端口全部来自 harness 环境变量，测试文件无写死端口/地址/阈值。
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

VERIFIER_DIR = Path(__file__).resolve().parent
PACKAGE_ROOT = VERIFIER_DIR.parent

failures: list[str] = []


def ok(message: str) -> None:
    print(f"OK   {message}")


def fail(message: str) -> None:
    failures.append(message)
    print(f"FAIL {message}")


def require_text(path: Path, needles: list[str], description: str) -> None:
    text = path.read_text(encoding="utf-8")
    missing = [needle for needle in needles if needle not in text]
    if missing:
        fail(f"{path.relative_to(PACKAGE_ROOT)}: missing {missing}")
    else:
        ok(f"{path.relative_to(PACKAGE_ROOT)}: {description} ({len(needles)} carriers)")


def audit_python_tests() -> None:
    forbidden_strings = ["127.0.0.1", "localhost"]
    forbidden_ports = {8080, 5173, 5432}
    test_files = sorted(VERIFIER_DIR.glob("test_*.py"))
    if not test_files:
        fail("no test_*.py found")
        return
    for path in test_files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        bad: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant):
                value = node.value
                if isinstance(value, str) and any(s in value for s in forbidden_strings):
                    bad.append(f"str literal {value!r} at line {node.lineno}")
                if isinstance(value, int) and not isinstance(value, bool) and value in forbidden_ports:
                    bad.append(f"port literal {value} at line {node.lineno}")
        if bad:
            fail(f"{path.name}: hardcoded endpoints/ports: {bad}")
        else:
            ok(f"{path.name}: AST scan clean (no hardcoded host/port literals)")

    harness = VERIFIER_DIR / "harness.py"
    text = harness.read_text(encoding="utf-8")
    env_names = [
        "B5_WORKSPACE",
        "B5_MAVEN",
        "B5_MAVEN_REPO",
        "B5_DB_MODE",
        "B5_DB_URL",
        "B5_RENEWAL_DAYS",
        "B5_P95_THRESHOLD_MS",
        "B5_ERROR_RATE_MAX",
        "B5_CONCURRENCY_N",
        "B5_CONCURRENCY_ROUNDS",
        "B5_NODE_MODULES",
        "B5_JAVA",
    ]
    missing = [name for name in env_names if f'"{name}"' not in text]
    if missing:
        fail(f"harness.py: missing env carriers {missing}")
    else:
        ok(f"harness.py: env carriers present ({len(env_names)} names)")

    concurrency = (VERIFIER_DIR / "test_renewal_concurrency.py").read_text(encoding="utf-8")
    if "cfg.p95_threshold_ms" in concurrency and "cfg.error_rate_max" in concurrency and "cfg.renewal_days" in concurrency:
        ok("test_renewal_concurrency.py: thresholds/days read from WorkspaceConfig, not literals")
    else:
        fail("test_renewal_concurrency.py: missing config reads for thresholds/days")


def audit_migrations() -> None:
    for workspace in ("initial", "reference"):
        backend = PACKAGE_ROOT / workspace / "backend"
        sql = (backend / "src/main/resources/db/migration/V1__init.sql").read_text(encoding="utf-8")
        seed = (backend / "src/main/resources/db/migration/V2__seed.sql").read_text(encoding="utf-8")
        down1 = (backend / "src/main/resources/db/rollback/V1__init__down.sql").read_text(encoding="utf-8")
        down2 = (backend / "src/main/resources/db/rollback/V2__seed__down.sql").read_text(encoding="utf-8")
        if all(token in sql for token in ("CREATE TABLE members", "CREATE TABLE renewal_orders", "CREATE TABLE renewal_records")):
            ok(f"{workspace}: V1__init.sql creates 3 tables")
        else:
            fail(f"{workspace}: V1__init.sql incomplete")
        if seed.count("INSERT INTO") >= 3 and "虚构" in seed:
            ok(f"{workspace}: V2__seed.sql fictional seed inserts present")
        else:
            fail(f"{workspace}: V2__seed.sql missing fictional seed")
        if "DROP TABLE IF EXISTS" in down1 and "DELETE FROM" in down2:
            ok(f"{workspace}: rollback down scripts present")
        else:
            fail(f"{workspace}: rollback scripts incomplete")


def audit_config_carriers() -> None:
    for workspace in ("initial", "reference"):
        backend = PACKAGE_ROOT / workspace / "backend"
        app_yml = backend / "src/main/resources/application.yml"
        h2_yml = backend / "src/main/resources/application-h2.yml"
        require_text(
            app_yml,
            [
                "${B5_SERVER_PORT:8080}",
                "${B5_DB_URL:",
                "${B5_DB_USER:",
                "${B5_DB_PASSWORD:",
                "${B5_RENEWAL_DAYS:30}",
            ],
            "env placeholders",
        )
        require_text(h2_yml, ["${B5_H2_URL:"], "H2 URL env placeholder")

        java_files = sorted((backend / "src/main/java").rglob("*.java"))
        violations: list[str] = []
        for path in java_files:
            text = path.read_text(encoding="utf-8")
            if re.search(r"plusDays\(\s*\d+\s*\)", text):
                violations.append(f"{path.name}: hardcoded plusDays literal")
            if re.search(r"jdbc:(postgresql|h2):", text):
                violations.append(f"{path.name}: hardcoded jdbc url")
            if re.search(r"\b(8080|5173)\b", text):
                violations.append(f"{path.name}: hardcoded port")
        if violations:
            fail(f"{workspace} java: {violations}")
        else:
            ok(f"{workspace}: {len(java_files)} Java sources clean (days/url/port not hardcoded)")

        service = (backend / "src/main/java/com/b5/renewal/service/RenewalService.java").read_text(encoding="utf-8")
        if '@Value("${app.renewal-days:30}")' in service and "plusDays(renewalDays)" in service:
            ok(f"{workspace}: RenewalService reads renewalDays from config and computes plusDays(renewalDays)")
        else:
            fail(f"{workspace}: RenewalService not using configurable renewalDays")

        frontend = PACKAGE_ROOT / workspace / "frontend"
        require_text(
            frontend / "vite.config.js",
            ["process.env.VITE_API_TARGET", "process.env.VITE_PORT"],
            "Vite env carriers",
        )
        vue_sources = [frontend / "src/views/RenewalPage.vue", frontend / "src/App.vue", frontend / "src/main.js"]
        vue_bad: list[str] = []
        for path in vue_sources:
            text = path.read_text(encoding="utf-8")
            if re.search(r"127\.0\.0\.1|localhost|:8080|:5173", text):
                vue_bad.append(path.name)
        if vue_bad:
            fail(f"{workspace} frontend: hardcoded host/port in {vue_bad}")
        else:
            ok(f"{workspace} frontend: {len(vue_sources)} sources use relative /api (no hardcoded host/port)")


def main() -> int:
    print("== config carrier & no-hardcode audit ==")
    audit_config_carriers()
    audit_python_tests()
    audit_migrations()
    if failures:
        print(f"AUDIT_FAILED: {len(failures)} issue(s)")
        return 1
    print("AUDIT_OK: all tunables carried by env/CLI/config placeholders; no hardcoded hosts/ports/days")
    return 0


if __name__ == "__main__":
    sys.exit(main())
