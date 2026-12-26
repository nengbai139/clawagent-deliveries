#!/usr/bin/env python3
"""用 AST 扫描参考解，证明配置走 env 载体且无硬编码绝对路径/密钥。"""
from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV_NAME_RE = re.compile(r"^AD_PIPELINE_[A-Z0-9_]+$")
SECRET_RE = re.compile(r"(sk-[A-Za-z0-9]{8,}|AKIA[0-9A-Z]{12,}|password\s*=|secret\s*=)", re.IGNORECASE)


def scan_file(path: Path) -> dict:
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path))
    rel = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path)
    env_accesses: list[dict] = []
    env_constants: list[dict] = []
    defaults: list[dict] = []
    absolute_paths: list[dict] = []
    secret_like: list[dict] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    if target.id.startswith("DEFAULT_") and isinstance(node.value, ast.Constant):
                        if isinstance(node.value.value, (int, float, str)) and not isinstance(node.value.value, bool):
                            defaults.append(
                                {"file": rel, "line": node.lineno, "name": target.id, "value": node.value.value}
                            )
                    if target.id.endswith("_ENV") and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                        env_constants.append(
                            {"file": rel, "line": node.lineno, "name": target.id, "value": node.value.value}
                        )

        if isinstance(node, ast.Call):
            func = node.func
            is_environ_get = (
                isinstance(func, ast.Attribute)
                and func.attr == "get"
                and isinstance(func.value, ast.Attribute)
                and func.value.attr == "environ"
            )
            is_getenv = isinstance(func, ast.Attribute) and func.attr == "getenv"
            if (is_environ_get or is_getenv) and node.args:
                env_accesses.append(
                    {
                        "file": rel,
                        "line": node.lineno,
                        "method": "os.environ.get" if is_environ_get else "os.getenv",
                    }
                )
            if (
                isinstance(func, ast.Attribute)
                and func.attr == "__getitem__"
                and isinstance(func.value, ast.Attribute)
                and func.value.attr == "environ"
            ):
                env_accesses.append({"file": rel, "line": node.lineno, "method": "os.environ[]"})

        if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Attribute) and node.value.attr == "environ":
            env_accesses.append({"file": rel, "line": node.lineno, "method": "os.environ[]"})

        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            value = node.value
            if value.startswith("/") or re.match(r"^[A-Za-z]:\\", value):
                absolute_paths.append({"file": rel, "line": node.lineno, "value": value})
            if ENV_NAME_RE.match(value):
                env_constants.append({"file": rel, "line": node.lineno, "name": "<literal>", "value": value})
            if SECRET_RE.search(value):
                secret_like.append({"file": rel, "line": node.lineno, "pattern": SECRET_RE.search(value).group(0)})

    dedup_env_constants = []
    seen = set()
    for item in env_constants:
        key = (item["file"], item["line"], item["value"])
        if key not in seen:
            seen.add(key)
            dedup_env_constants.append(item)

    return {
        "file": rel,
        "env_accesses": env_accesses,
        "env_var_constants": sorted(dedup_env_constants, key=lambda i: (i["file"], i["line"], i["value"])),
        "defaults": defaults,
        "absolute_path_literals": absolute_paths,
        "secret_like_literals": secret_like,
    }


def scan_solution(solution_dir: Path) -> dict:
    files = sorted(solution_dir.glob("*.py"))
    results = [scan_file(path) for path in files]
    env_vars = sorted(
        {
            item["value"]
            for result in results
            for item in result["env_var_constants"]
        }
        | {item["name"] for result in results for item in result["defaults"] if item["name"].endswith("_ENV")}
    )
    return {
        "solution_dir": solution_dir.name,
        "files": [result["file"] for result in results],
        "env_vars": env_vars,
        "env_accesses": [item for result in results for item in result["env_accesses"]],
        "defaults": [item for result in results for item in result["defaults"]],
        "absolute_path_literals": [
            item for result in results for item in result["absolute_path_literals"]
        ],
        "secret_like_literals": [item for result in results for item in result["secret_like_literals"]],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AST 扫描参考解的配置载体")
    parser.add_argument("--solution", default="solution")
    args = parser.parse_args(argv)
    solution_dir = Path(args.solution)
    if not solution_dir.is_absolute():
        candidate = (Path.cwd() / solution_dir).resolve()
        solution_dir = candidate if candidate.exists() else (ROOT / solution_dir).resolve()
    report = scan_solution(solution_dir)
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    if report["absolute_path_literals"] or report["secret_like_literals"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
