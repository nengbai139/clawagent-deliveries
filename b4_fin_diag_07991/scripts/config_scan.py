"""AST 扫描：证明配置默认值没有散落在 config.py 之外。

扫描 b4_fin_diag_07991 下除 workspace/config.py 外的全部 .py 文件，
检查字符串/整数常量是否命中 config.py 中由空环境变量解析出的默认值
（忽略文档字符串，扫描器自身不写死任何默认值）。
"""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

B4_ROOT = Path(__file__).resolve().parent.parent
WORKSPACE_DIR = B4_ROOT / "workspace"
if str(WORKSPACE_DIR) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_DIR))

import config  # noqa: E402

CONFIG_FILE = WORKSPACE_DIR / "config.py"
SKIP_DIRS = {".pglocal", ".venv", "__pycache__", ".pytest_cache", "audit"}


def _defaults() -> tuple[set[str], set[int]]:
    defaults = config.load_settings(env={})
    forbidden_strings = {
        defaults.pg_host,
        defaults.pg_user,
        defaults.pg_password,
        defaults.pg_db,
    }
    forbidden_ints = {
        defaults.pg_port,
        defaults.slow_query_limit,
        int(defaults.slow_p95_ms),
        defaults.lock_timeout_ms,
    }
    return forbidden_strings, forbidden_ints


def _docstring_nodes(tree: ast.AST) -> set[int]:
    ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.body and isinstance(node.body[0], ast.Expr):
                value = node.body[0].value
                if isinstance(value, ast.Constant) and isinstance(value.value, str):
                    ids.add(id(value))
    return ids


def scan() -> dict:
    forbidden_strings, forbidden_ints = _defaults()
    violations: list[dict] = []
    scanned = 0
    for path in sorted(B4_ROOT.rglob("*.py")):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.resolve() == CONFIG_FILE.resolve():
            continue
        scanned += 1
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        skip = _docstring_nodes(tree)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Constant) or id(node) in skip:
                continue
            value = node.value
            if isinstance(value, str) and value in forbidden_strings:
                violations.append(
                    {
                        "file": str(path.relative_to(B4_ROOT)),
                        "line": node.lineno,
                        "value": value,
                    }
                )
            elif isinstance(value, bool):
                continue
            elif isinstance(value, int) and value in forbidden_ints:
                violations.append(
                    {
                        "file": str(path.relative_to(B4_ROOT)),
                        "line": node.lineno,
                        "value": value,
                    }
                )
    return {
        "ok": not violations,
        "config_file": str(CONFIG_FILE.relative_to(B4_ROOT)),
        "scanned_python_files": scanned,
        "forbidden_strings": sorted(forbidden_strings),
        "forbidden_ints": sorted(forbidden_ints),
        "violations": violations,
    }


def main() -> int:
    result = scan()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
