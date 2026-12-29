#!/usr/bin/env python3
"""AST scan proving order 22630 verifier thresholds live in rubric.yaml.

Scans cryptopatch_rsa_aes_13617/verifier/checks.py for numeric literals that
duplicate rubric thresholds (points, pass thresholds, deduction, blocking
limit, error-rate max). Exit 0 when none are found.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
CHECKS_PY = REPO_ROOT / "cryptopatch_rsa_aes_13617" / "verifier" / "checks.py"
RUBRIC_YAML = REPO_ROOT / "cryptopatch_rsa_aes_13617" / "verifier" / "rubric.yaml"
FORBIDDEN_THRESHOLD_LITERALS = {80, 25, 18, 15, 20, 10, 0.005}


def scan() -> list[tuple[int, object]]:
    tree = ast.parse(CHECKS_PY.read_text(encoding="utf-8"))
    hits = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, (int, float))
            and not isinstance(node.value, bool)
            and node.value in FORBIDDEN_THRESHOLD_LITERALS
        ):
            hits.append((node.lineno, node.value))
    return sorted(hits)


def main() -> int:
    hits = scan()
    source = CHECKS_PY.read_text(encoding="utf-8")
    print(f"scan {CHECKS_PY.relative_to(REPO_ROOT)}: forbidden_literals={hits}")
    print(f"reads rubric: {'load_rubric' in source} path={RUBRIC_YAML.relative_to(REPO_ROOT)}")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
