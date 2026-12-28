#!/usr/bin/env python3
"""静态反作弊审计：检查 workspace 未泄露参考解、判分测试不依赖参考解/不跳过。"""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GRADING_TESTS = [
    "test/migration_test.py",
    "test/cache_test.py",
    "test/concurrency_test.py",
    "test/perf_test.py",
    "test/conftest.py",
    "test/helpers.py",
    "test/config.py",
]
WORKSPACE_FILES = [
    "workspace/migrations/V1__init.sql",
    "workspace/migrations/V2__add_balance_index.sql",
    "workspace/src/db.py",
    "workspace/src/models.py",
    "workspace/src/ledger_service.py",
    "workspace/src/balance_service.py",
    "workspace/src/cache.py",
]

# 仅参考解才应出现的实现片段（不得出现在 workspace 中）。
REFERENCE_MARKERS = [
    "ON CONFLICT (idempotency_key) DO NOTHING",
    "SELECT account_id, balance_cents FROM account_balances WHERE account_id = %s FOR UPDATE",
    "DROP INDEX IF EXISTS idx_ledger_entries_account_posted",
    "idx_ledger_entries_account_posted ON ledger_entries",
    "cache.invalidate(account_id)",
]


def main() -> int:
    findings: list[str] = []
    checks: list[dict] = []

    # 1. workspace 不得包含参考解实现标记
    leaks = []
    for rel in WORKSPACE_FILES:
        text = (ROOT / rel).read_text(encoding="utf-8")
        for marker in REFERENCE_MARKERS:
            if marker in text:
                leaks.append(f"{rel}: contains reference marker {marker!r}")
    checks.append(
        {
            "name": "workspace_does_not_contain_reference_implementation",
            "passed": not leaks,
            "details": leaks,
        }
    )
    findings.extend(leaks)

    # 2. 判分测试不得引用/读取 reference_solution
    ref_refs = []
    for rel in GRADING_TESTS:
        text = (ROOT / rel).read_text(encoding="utf-8")
        if "reference_solution" in text:
            ref_refs.append(f"{rel}: mentions reference_solution")
    checks.append(
        {
            "name": "grading_tests_do_not_depend_on_reference_solution",
            "passed": not ref_refs,
            "details": ref_refs,
        }
    )
    findings.extend(ref_refs)

    # 3. 判分测试不得跳过、xfail 或提前退出
    bypass_tokens = ["pytest.skip", "pytest.mark.skip", "skipif", "xfail", "sys.exit(0)"]
    bypass = []
    for rel in GRADING_TESTS:
        text = (ROOT / rel).read_text(encoding="utf-8")
        for token in bypass_tokens:
            if token in text:
                bypass.append(f"{rel}: contains bypass token {token!r}")
    checks.append(
        {
            "name": "grading_tests_have_no_skip_or_xfail_bypass",
            "passed": not bypass,
            "details": bypass,
        }
    )
    findings.extend(bypass)

    # 4. 判分测试或 helpers 不得直接读取 src 源码文件内容
    source_reads = []
    for rel in GRADING_TESTS:
        text = (ROOT / rel).read_text(encoding="utf-8")
        if "read_text" in text and rel != "test/helpers.py":
            source_reads.append(f"{rel}: uses read_text")
    # helpers.py uses no read_text either; ensure it actually doesn't.
    if "read_text" in (ROOT / "test/helpers.py").read_text(encoding="utf-8"):
        source_reads.append("test/helpers.py: uses read_text")
    checks.append(
        {
            "name": "grading_tests_do_not_read_solution_source_files",
            "passed": not source_reads,
            "details": source_reads,
        }
    )
    findings.extend(source_reads)

    # 5. verifier 的 21 项检查与测试函数一一对应，权重合计 100
    sys.path.insert(0, str(ROOT / "verifier"))
    import checks as verifier_checks  # noqa: E402

    defined: dict[str, set[str]] = {}
    for rel in [
        "test/migration_test.py",
        "test/cache_test.py",
        "test/concurrency_test.py",
        "test/perf_test.py",
    ]:
        tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
        defined[rel] = {
            node.name for node in tree.body if isinstance(node, ast.FunctionDef)
        }
    missing = []
    for check in verifier_checks.CHECKS:
        file_part, func = check["test"].split("::")
        if func not in defined.get(file_part, set()):
            missing.append(check["test"])
    total_weight = sum(check["weight"] for check in verifier_checks.CHECKS)
    checks.append(
        {
            "name": "verifier_checks_match_test_functions_and_sum_100",
            "passed": not missing and total_weight == 100.0,
            "details": {
                "checks": len(verifier_checks.CHECKS),
                "total_weight": total_weight,
                "missing": missing,
            },
        }
    )
    if missing or total_weight != 100.0:
        findings.append(f"verifier mapping mismatch: missing={missing} weight={total_weight}")

    # 6. mutation_report.txt 存在且 6 个变异体 killed >= 80%
    report_path = ROOT / "mutation_report.txt"
    report_ok = False
    report_detail = "missing"
    if report_path.exists():
        report_text = report_path.read_text(encoding="utf-8")
        killed = report_text.count("status=KILLED")
        survived = report_text.count("status=SURVIVED")
        report_detail = f"killed={killed} survived={survived}"
        report_ok = killed == 6 and survived == 0
    checks.append(
        {
            "name": "mutation_report_has_six_killed_mutants",
            "passed": report_ok,
            "details": report_detail,
        }
    )
    if not report_ok:
        findings.append(f"mutation report check failed: {report_detail}")

    result = {
        "audit_passed": not findings,
        "finding_count": len(findings),
        "findings": findings,
        "checks": checks,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not findings else 1


if __name__ == "__main__":
    raise SystemExit(main())