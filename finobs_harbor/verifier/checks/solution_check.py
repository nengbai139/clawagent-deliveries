#!/usr/bin/env python3
"""运行参考解全部 pytest 测试，验证参考解通过判分。"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import REFERENCE, ensure_database, fail, pass_, run_pytest  # noqa: E402


def main() -> int:
    try:
        ensure_database()
    except Exception as exc:
        return fail(f"solution_check: database not reachable: {exc}")
    result = run_pytest(["tests"])
    if result.returncode != 0:
        return fail(f"solution_check: reference tests failed (exit_code={result.returncode})")
    return pass_(f"solution_check: reference pytest suite passed in {REFERENCE.name}/tests")


if __name__ == "__main__":
    raise SystemExit(main())
