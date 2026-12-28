#!/usr/bin/env python3
"""AST 扫描：证明判分阈值集中在 test/config.py 且全部来自环境变量。

检查项：
  1. test/config.py 中每个阈值 getter 都通过 os.environ.get(<ENV_NAME>, <默认值>) 读取；
  2. 判分测试文件（migration/cache/concurrency/perf + helpers）与参考解源码中
     不出现阈值字面量（30.0 / 0.2 / 0.002 / 1000000 / 2000）；
  3. 输出环境变量 -> 默认值（即回滚值）清单。
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

THRESHOLD_LITERALS = {30.0, 30, 0.2, 0.002, 1_000_000, 2000.0, 2000}
SCAN_FILES = [
    "test/migration_test.py",
    "test/cache_test.py",
    "test/concurrency_test.py",
    "test/perf_test.py",
    "test/helpers.py",
    "reference_solution/src/db.py",
    "reference_solution/src/ledger_service.py",
    "reference_solution/src/balance_service.py",
    "reference_solution/src/cache.py",
]


def scan_config() -> tuple[list[dict], list[str]]:
    issues: list[str] = []
    entries: list[dict] = []
    path = ROOT / "test" / "config.py"
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    functions = {
        node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)
    }
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef):
            continue
        env_name = None
        default_repr = None
        calls = [
            sub
            for sub in ast.walk(node)
            if isinstance(sub, ast.Call)
            and isinstance(sub.func, ast.Attribute)
            and sub.func.attr == "get"
        ]
        for call in calls:
            if (
                isinstance(call.func.value, ast.Attribute)
                and call.func.value.attr == "environ"
                and call.args
                and isinstance(call.args[0], ast.Constant)
                and isinstance(call.args[0].value, str)
            ):
                env_name = call.args[0].value
                if len(call.args) >= 2:
                    default_repr = ast.unparse(call.args[1])
        if env_name is None:
            issues.append(f"{node.name}: no os.environ.get(<str>, <default>) call")
            continue
        entries.append(
            {
                "function": node.name,
                "env": env_name,
                "rollback_default": default_repr,
            }
        )
    if not functions:
        issues.append("test/config.py has no threshold functions")
    return entries, issues


def scan_literals() -> list[str]:
    issues: list[str] = []
    for rel in SCAN_FILES:
        path = ROOT / rel
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
                if node.value in THRESHOLD_LITERALS:
                    issues.append(
                        f"{rel}:{getattr(node, 'lineno', '?')}: literal {node.value!r}"
                    )
    return issues


def main() -> int:
    entries, issues = scan_config()
    issues.extend(scan_literals())
    print("threshold_config:")
    for entry in entries:
        print(
            f"  {entry['function']} -> env {entry['env']} "
            f"(default/rollback={entry['rollback_default']})"
        )
    print(f"scanned_files={len(SCAN_FILES)} threshold_literal_violations={len(issues)}")
    for issue in issues:
        print(f"  VIOLATION: {issue}")
    if issues:
        print("RESULT: FAIL")
        return 1
    print("RESULT: PASS (no threshold literals outside test/config.py)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())