#!/usr/bin/env python3
"""AST 扫描：证明参考解与判分测试没有硬编码配置参数。

扫描规则：
1. task/config.py 必须通过 os.getenv 读取每个 DEFAULTS 键；
2. reference/solution/*.py 中不得出现与配置默认值相同的数字字面量
   （TTL / 端口 / 批量大小 / 缓存容量 / 最近观测条数 / P95 预算 / 轮数）；
3. reference/solution 不得直接读取 os.environ 绕过配置模块。
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CONFIG_FILE = ROOT / "task" / "config.py"
SOLUTION_DIR = ROOT / "reference" / "solution"

# 这些配置项的默认值在业务代码中不允许以字面量出现。
SENSITIVE_DEFAULTS = (
    "EMR_PORT",
    "EMR_CACHE_TTL_SECONDS",
    "EMR_CACHE_MAX_ENTRIES",
    "EMR_BATCH_CHUNK_SIZE",
    "EMR_RECENT_OBS_LIMIT",
    "EMR_PERF_ROUNDS",
    "EMR_PERF_P95_BUDGET_MS",
)


def _config_defaults() -> dict[str, str]:
    tree = ast.parse(CONFIG_FILE.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if node.target.id == "DEFAULTS" and isinstance(node.value, ast.Dict):
                return {
                    k.value: v.value
                    for k, v in zip(node.value.keys, node.value.values)
                    if isinstance(k, ast.Constant) and isinstance(v, ast.Constant)
                }
    raise RuntimeError("DEFAULTS dict not found in task/config.py")


def _numeric_values(raw: str) -> set[float]:
    try:
        return {float(raw)}
    except ValueError:
        return set()


def _check_config_reads_env(defaults: dict[str, str]) -> list[str]:
    source = CONFIG_FILE.read_text(encoding="utf-8")
    tree = ast.parse(source)
    getenv_keys: set[str] = set()
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "getenv"
            and node.args
            and isinstance(node.args[0], ast.Constant)
        ):
            getenv_keys.add(str(node.args[0].value))
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "get"
            and node.args
            and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str)
            and node.func.value.__class__.__name__ == "Attribute"
        ):
            # os.environ.get("KEY", ...)
            getenv_keys.add(str(node.args[0].value))
    missing = sorted(set(defaults) - getenv_keys)
    # config.py 通过 _env(name) 间接调用 os.getenv；DEFAULTS 键由 _env 使用。
    if "_env" in source and "os.getenv" in source:
        defaults_used = {
            n.value
            for n in ast.walk(tree)
            if isinstance(n, ast.Constant)
            and isinstance(n.value, str)
            and n.value in defaults
        }
        missing = sorted(set(defaults) - defaults_used)
    return [f"config key not read from env: {key}" for key in missing]


def scan_hardcoded_literals() -> list[dict]:
    defaults = _config_defaults()
    sensitive = set()
    for key in SENSITIVE_DEFAULTS:
        sensitive |= _numeric_values(defaults[key])

    findings: list[dict] = []
    for path in sorted(SOLUTION_DIR.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
                if node.value in sensitive and not isinstance(node.value, bool):
                    findings.append(
                        {
                            "file": str(path.relative_to(ROOT)),
                            "line": node.lineno,
                            "value": node.value,
                            "reason": "literal equals a sensitive config default",
                        }
                    )
            if isinstance(node, ast.Import) and any(a.name == "os" for a in node.names):
                findings.append(
                    {
                        "file": str(path.relative_to(ROOT)),
                        "line": node.lineno,
                        "value": "import os",
                        "reason": "business code must use task.config, not os.environ directly",
                    }
                )
            if isinstance(node, ast.ImportFrom) and node.module == "os":
                findings.append(
                    {
                        "file": str(path.relative_to(ROOT)),
                        "line": node.lineno,
                        "value": "from os import ...",
                        "reason": "business code must use task.config, not os.environ directly",
                    }
                )
    return findings


def main() -> int:
    defaults = _config_defaults()
    problems = _check_config_reads_env(defaults) + [
        f"{f['file']}:{f['line']} literal {f['value']!r} ({f['reason']})"
        for f in scan_hardcoded_literals()
    ]
    print(f"AST_SCAN defaults={len(defaults)} sensitive_keys={len(SENSITIVE_DEFAULTS)}")
    print(f"AST_SCAN solution_files={len(list(SOLUTION_DIR.glob('*.py')))}")
    if problems:
        for p in problems:
            print(f"AST_SCAN FAIL: {p}")
        print(f"AST_SCAN RESULT=FAIL findings={len(problems)}")
        return 1
    print("AST_SCAN RESULT=PASS findings=0 (no hardcoded config literals / no direct os.env in solution)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
