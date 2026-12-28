#!/usr/bin/env python3
"""Static anti-cheat audit for the grader.

Checks that grading code:
  * does not import or exec target/submission code;
  * does not hardcode expected order ids or seed-specific row values;
  * does not contain shell execution / eval / remote URL calls;
  * does not have a target-name based pass shortcut;
  * keeps thresholds in configuration (env-readable) rather than inline in
    the assertion logic.
Prints a line-level JSON report and exits non-zero on any finding.
"""
from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List

FILES = [
    "grader/run.py",
    "grader/config.py",
    "grader/locustfile.py",
    "grader/checks/capacity_check.py",
    "grader/checks/correctness_check.py",
    "grader/checks/mutation_check.py",
]

FORBIDDEN_SNIPPETS = [
    ("exec_or_eval", re.compile(r"\b(eval|exec)\s*\(")),
    ("shell_exec", re.compile(r"\bos\.system\s*\(|shell\s*=\s*True")),
    ("remote_url", re.compile(r"https?://(?!127\.0\.0\.1|localhost)")),
    ("hardcoded_uuid", re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")),
]

# Files that must never mention the reference solution or target internals.
NO_REFERENCE_FILES = [
    "grader/config.py",
    "grader/locustfile.py",
    "grader/checks/capacity_check.py",
    "grader/checks/correctness_check.py",
    "grader/checks/mutation_check.py",
]

THRESHOLD_LITERALS = [
    # Values that must come from grader/config.py env vars, not inline assertions.
    "500", "800", "0.1", "100",
]


def audit_grader(root: Path) -> Dict[str, Any]:
    findings: List[Dict[str, Any]] = []
    scanned: List[Dict[str, Any]] = []

    for relative in FILES:
        path = root / relative
        if not path.is_file():
            findings.append({"file": relative, "line": 0, "rule": "missing_file", "detail": "not found"})
            continue
        text = path.read_text(encoding="utf-8")
        lines = text.splitlines()
        scanned.append({"file": relative, "lines": len(lines)})

        for line_no, line in enumerate(lines, start=1):
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            for rule, pattern in FORBIDDEN_SNIPPETS:
                if pattern.search(line):
                    findings.append(
                        {"file": relative, "line": line_no, "rule": rule, "detail": line.strip()[:160]}
                    )

        if relative in NO_REFERENCE_FILES and "reference_solution" in text:
            for line_no, line in enumerate(lines, start=1):
                if "reference_solution" in line:
                    findings.append(
                        {
                            "file": relative,
                            "line": line_no,
                            "rule": "reference_leak",
                            "detail": line.strip()[:160],
                        }
                    )

        if relative.endswith("run.py"):
            if re.search(r"^\s*(from|import)\s+src\b", text, re.MULTILINE):
                findings.append(
                    {"file": relative, "line": 0, "rule": "imports_target_code", "detail": "imports src.*"}
                )
            # Target name must only select an overlay directory, never an
            # automatic pass/bypass. Check there is no `passed = ... target`.
            for line_no, line in enumerate(lines, start=1):
                if "passed" in line and "target" in line:
                    findings.append(
                        {
                            "file": relative,
                            "line": line_no,
                            "rule": "target_based_verdict",
                            "detail": line.strip()[:160],
                        }
                    )

        if relative.endswith("capacity_check.py"):
            try:
                tree = ast.parse(text)
            except SyntaxError as exc:
                findings.append({"file": relative, "line": exc.lineno or 0, "rule": "syntax", "detail": str(exc)})
                continue
            # Threshold numbers must not appear inline in evaluate_rounds;
            # they arrive via the Thresholds object built from config env vars.
            for func in tree.body:
                if isinstance(func, ast.FunctionDef) and func.name == "evaluate_rounds":
                    for node in ast.walk(func):
                        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
                            if isinstance(node.value, bool):
                                continue
                            if node.value in (500, 500.0, 800, 800.0, 0.1, 100, 100.0):
                                findings.append(
                                    {
                                        "file": relative,
                                        "line": getattr(node, "lineno", 0),
                                        "rule": "hardcoded_threshold",
                                        "detail": repr(node.value),
                                    }
                                )

    return {"passed": not findings, "scanned": scanned, "findings": findings}


def main(argv=None) -> int:
    root = Path(argv[0]).resolve() if argv else Path(__file__).resolve().parents[2]
    result = audit_grader(root)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
