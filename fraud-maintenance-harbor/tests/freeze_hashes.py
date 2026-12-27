#!/usr/bin/env python3
"""Refresh FROZEN_TEST_HASHES in tests/grader.py and EXPECTED_GRADER_SHA256."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent
GRADER = TESTS / "grader.py"
EXPECTED = TESTS / "EXPECTED_GRADER_SHA256"
TRACKED = ("tests/test_scoring.py", "tests/dbutil.py", "tests/conftest.py")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    text = GRADER.read_text(encoding="utf-8")
    block = "FROZEN_TEST_HASHES = {\n" + "".join(
        f'    "{rel}": "{sha(ROOT / rel)}",\n' for rel in TRACKED
    ) + "}"
    text = re.sub(r"FROZEN_TEST_HASHES = \{[^}]*\}", block, text, count=1)
    GRADER.write_text(text, encoding="utf-8")
    digest = sha(GRADER)
    EXPECTED.write_text(digest + "  tests/grader.py\n", encoding="utf-8")
    print(f"frozen {len(TRACKED)} test files; grader sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
