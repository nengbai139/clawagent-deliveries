"""AST scan proving runtime parameters are not hardcoded outside config.py.

Checks every ``solution/*.py`` except ``config.py`` for:
  * integer literals with absolute value >= 2 (timeouts, retry counts, ranks,
    limits, batch sizes must come from ``Config``);
  * float literals (rate / latency thresholds);
  * connection-string literals (``postgresql://`` / ``postgres://``).

Prints a JSON report and exits non-zero when any finding is reported.
"""
from __future__ import annotations

import argparse
import ast
import json
import pathlib
import sys

TASK_ROOT = pathlib.Path(__file__).resolve().parents[1]
SOLUTION_DIR = TASK_ROOT / "solution"
ALLOWED = {"config.py"}
DSN_PREFIXES = ("postgresql://", "postgres://", "password=", "harbor:harbor")


def scan_solution(solution_dir: pathlib.Path | None = None) -> dict:
    root = pathlib.Path(solution_dir) if solution_dir else SOLUTION_DIR
    findings: list[dict] = []
    scanned: list[str] = []
    for path in sorted(root.glob("*.py")):
        if path.name in ALLOWED:
            continue
        scanned.append(path.name)
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant):
                value = node.value
                if type(value) is int and abs(value) >= 2:
                    findings.append(
                        {"file": f"solution/{path.name}", "line": node.lineno, "kind": "int_literal", "value": value}
                    )
                elif type(value) is float:
                    findings.append(
                        {"file": f"solution/{path.name}", "line": node.lineno, "kind": "float_literal", "value": value}
                    )
                elif isinstance(value, str) and any(prefix in value.lower() for prefix in DSN_PREFIXES):
                    findings.append(
                        {"file": f"solution/{path.name}", "line": node.lineno, "kind": "connection_string", "value": value}
                    )
    return {"scanned_files": scanned, "excluded": sorted(ALLOWED), "findings": findings}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AST scan for hardcoded runtime parameters")
    parser.add_argument("--solution-dir", default=None)
    args = parser.parse_args(argv)
    report = scan_solution(pathlib.Path(args.solution_dir) if args.solution_dir else None)
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return 1 if report["findings"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
