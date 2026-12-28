"""AST 扫描：证明参考解没有把可调参数写死在代码里。

扫描 `solution/migrate_and_backfill.py`：
1. 禁止出现连接串 / 主机 / 端口 / 种子路径 / SQL 路径字面量；
2. 禁止出现配置默认值数字字面量（batch_size=500、lock_timeout=5000、scale=4、2026 等）；
3. 禁止直接读 `os.environ` / `os.getenv`（统一走 `solution/config.py`）；
4. 必须通过 `settings.<attr>` 读取各参数。

输出 JSON；全部通过退出码 0，否则 1。
"""

from __future__ import annotations

import argparse
import ast
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TARGET = REPO_ROOT / "solution" / "migrate_and_backfill.py"

BANNED_STRING_PATTERNS = (
    "postgresql://",
    "postgres://",
    "localhost",
    "127.0.0.1",
    "5432",
    "55432",
    "fixtures/",
    "usage_events.json",
    "db/migrations",
    "001_up.sql",
    "001_down.sql",
    "PIPELINE_",
)
BANNED_NUMBERS = {4, 500, 5000, 2026, 5432, 55432}
REQUIRED_SETTINGS_ATTRS = (
    "batch_size",
    "amount_scale",
    "lock_timeout_ms",
    "up_sql_path",
    "down_sql_path",
    "period_start",
    "period_end",
    "seed_path",
)
ENV_FUNCS = {"getenv"}


def _docstring_nodes(tree: ast.AST) -> set[int]:
    """模块/类/函数 docstring 属于文档说明，不作为硬编码参数判定。"""
    ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", None)
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
                if isinstance(body[0].value.value, str):
                    ids.add(id(body[0].value))
    return ids


def scan(path: Path) -> dict:
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path))
    docstrings = _docstring_nodes(tree)

    banned_literals: list[str] = []
    env_access: list[str] = []
    settings_attrs: set[str] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Constant):
            if id(node) in docstrings:
                continue
            value = node.value
            if isinstance(value, str):
                for pattern in BANNED_STRING_PATTERNS:
                    if pattern in value:
                        banned_literals.append(f"line {node.lineno}: string {value!r} contains {pattern!r}")
            elif isinstance(value, (int, float)) and not isinstance(value, bool):
                if value in BANNED_NUMBERS:
                    banned_literals.append(f"line {node.lineno}: numeric literal {value!r}")
        elif isinstance(node, ast.Attribute):
            if isinstance(node.value, ast.Name) and node.value.id == "settings":
                settings_attrs.add(node.attr)
            if isinstance(node.value, ast.Name) and node.value.id == "os":
                env_access.append(f"line {node.lineno}: os.{node.attr}")
        elif isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Attribute) and func.attr in ENV_FUNCS:
                env_access.append(f"line {node.lineno}: call .{func.attr}()")
            if isinstance(func, ast.Name) and func.id in ENV_FUNCS:
                env_access.append(f"line {node.lineno}: call {func.id}()")
        elif isinstance(node, ast.ImportFrom):
            if node.module == "os":
                env_access.append(f"line {node.lineno}: from os import ...")
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "os":
                    env_access.append(f"line {node.lineno}: import os")

    missing_attrs = [a for a in REQUIRED_SETTINGS_ATTRS if a not in settings_attrs]
    passed = not banned_literals and not env_access and not missing_attrs
    return {
        "file": path.relative_to(REPO_ROOT).as_posix() if path.is_relative_to(REPO_ROOT) else str(path),
        "banned_literals": banned_literals,
        "env_access": env_access,
        "settings_attrs_found": sorted(settings_attrs),
        "settings_attrs_missing": missing_attrs,
        "passed": passed,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", default=str(DEFAULT_TARGET))
    args = parser.parse_args()
    report = scan(Path(args.target))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
