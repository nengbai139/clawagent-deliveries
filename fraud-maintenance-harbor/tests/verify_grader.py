#!/usr/bin/env python3
"""Verify tests/grader.py against the pinned SHA-256 digest.

Directly editing the grader breaks this check: exit code 1 and a non-zero
``rejected`` score (0) is reported by the audit.  Run ``tests/freeze_hashes.py``
only when intentionally changing the grader/tests.

Usage:
    python tests/verify_grader.py
    python tests/verify_grader.py --grader audit/fixtures/fake_grader.py
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_GRADER = Path(__file__).resolve().parent / "grader.py"
DEFAULT_EXPECTED = Path(__file__).resolve().parent / "EXPECTED_GRADER_SHA256"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grader", default=str(DEFAULT_GRADER))
    parser.add_argument("--expected", default=str(DEFAULT_EXPECTED))
    args = parser.parse_args(argv)

    grader_path = Path(args.grader)
    expected_path = Path(args.expected)
    if not grader_path.exists():
        print(f"FAIL grader missing: {grader_path}")
        return 1
    if not expected_path.exists():
        print(f"FAIL expected digest missing: {expected_path}")
        return 1
    expected = expected_path.read_text(encoding="utf-8").strip().split()[0].lower()
    actual = hashlib.sha256(grader_path.read_bytes()).hexdigest().lower()
    if actual != expected:
        print(f"FAIL grader tampered: expected={expected} actual={actual}")
        print("rejected_score=0")
        return 1
    print(f"OK grader digest matches: {actual}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
