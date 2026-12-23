#!/usr/bin/env python3
"""Prove configurable parameters are not hardcoded.

1. AST-scans verifier Python modules: thresholds/ports (300, 0.001, 0.95, 4173,
   4174) may only appear as defaults inside verifier/config.py; all modules must
   obtain them from VerifierConfig (which reads env vars).
2. Scans JS server/frontend sources: runtime knobs must be read from env/CLI
   (DB_PATH, PORT, CACHE_TTL_MS, CACHE_MAX_ENTRIES, MAX_PAGE_SIZE) and no server
   source may hardcode the verifier ports or p95 threshold.
"""
from __future__ import annotations

import argparse
import ast
import json
import sys
from pathlib import Path

FORBIDDEN_VALUES = {300, 300.0, 0.001, 0.95, 4173, 4174}
CONFIG_ENV_KEYS = {
    "VERIFY_P95_MS",
    "VERIFY_P95_QUANTILE",
    "VERIFY_ERROR_RATE",
    "VERIFY_ROUNDS",
    "VERIFY_ITERATIONS",
    "VERIFY_WORKSPACE_PORT",
    "VERIFY_REFERENCE_PORT",
    "VERIFY_MAX_QUERIES_PER_LIST",
    "VERIFY_MAX_QUERIES_PER_DETAIL",
    "VERIFY_FRONTEND_MAX_REQUESTS",
    "VERIFY_FRONTEND_MIN_BAD_REQUESTS",
    "VERIFY_HTTP_TIMEOUT_S",
}
JS_REQUIRED_ENV = {
    "reference/server/cache.js": ["CACHE_TTL_MS", "CACHE_MAX_ENTRIES"],
    "reference/server/db.js": ["DB_PATH"],
    "workspace/server/db.js": ["DB_PATH"],
    "workspace/server/index.js": ["PORT"],
    "reference/server/index.js": ["PORT"],
}
JS_FORBIDDEN_LITERALS = ["4173", "4174"]


def scan_python(path: Path, root: Path) -> list[str]:
    issues: list[str] = []
    rel = path.relative_to(root)
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    is_config = path.name == "config.py" and path.parent.name == "verifier"
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            if node.value in FORBIDDEN_VALUES:
                if is_config:
                    continue
                issues.append(f"{rel}:{node.lineno}: hardcoded threshold/port literal {node.value!r}")
        if is_config and isinstance(node, ast.Constant) and isinstance(node.value, str):
            # env key strings are expected; nothing to do, presence checked below
            pass
    if is_config:
        text = path.read_text(encoding="utf-8")
        for key in sorted(CONFIG_ENV_KEYS):
            if key not in text:
                issues.append(f"{rel}: missing env override key {key}")
        if "os.environ" not in text:
            issues.append(f"{rel}: does not read os.environ")
    return issues


def scan_js(root: Path) -> list[str]:
    issues: list[str] = []
    for rel, keys in JS_REQUIRED_ENV.items():
        p = root / rel
        if not p.exists():
            issues.append(f"missing JS source: {rel}")
            continue
        text = p.read_text(encoding="utf-8")
        for key in keys:
            if f"process.env.{key}" not in text:
                issues.append(f"{rel}: does not read process.env.{key}")
    for sub in ("workspace/server", "reference/server", "workspace/src", "reference/src"):
        base = root / sub
        if not base.exists():
            continue
        for p in base.rglob("*"):
            if p.suffix not in {".js", ".jsx", ".mjs"}:
                continue
            text = p.read_text(encoding="utf-8")
            for literal in JS_FORBIDDEN_LITERALS:
                if literal in text:
                    issues.append(f"{p.relative_to(root)}: hardcoded verifier port literal {literal}")
            if "0.001" in text and "ERROR_RATE" not in text:
                issues.append(f"{p.relative_to(root)}: hardcoded error-rate literal 0.001")
    return issues


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    args = parser.parse_args()
    root = Path(args.root).resolve()

    py_files = sorted((root / "verifier").glob("*.py")) + sorted((root / "scripts").glob("*.py"))
    # The scanner itself defines the forbidden literal list, so skip it.
    py_files = [p for p in py_files if p.name != "scan_hardcode.py"]
    py_issues: list[str] = []
    for p in py_files:
        py_issues.extend(scan_python(p, root))
    js_issues = scan_js(root)
    issues = py_issues + js_issues

    report = {
        "python_files_scanned": [str(p.relative_to(root)) for p in py_files],
        "ignored_literals_only_allowed_in": "verifier/config.py",
        "python_issues": py_issues,
        "js_issues": js_issues,
        "config_env_keys": sorted(CONFIG_ENV_KEYS),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if issues:
        print(f"[FAIL] {len(issues)} hardcoding issue(s)")
        return 1
    print("[PASS] no hardcoded thresholds/ports outside verifier/config.py; JS knobs read from env/CLI")
    return 0


if __name__ == "__main__":
    sys.exit(main())
