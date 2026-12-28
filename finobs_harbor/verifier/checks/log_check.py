#!/usr/bin/env python3
"""校验结构化日志：event / trace_id / duration_ms 字段与拒绝原因记录。"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import ensure_database, fail, pass_, run_pytest  # noqa: E402

TEST_TARGETS = ["tests/test_observe_log.py", "tests/test_reconcile_log.py"]


def main() -> int:
    try:
        ensure_database()
    except Exception as exc:
        return fail(f"log_check: database not reachable: {exc}")
    result = run_pytest(TEST_TARGETS)
    if result.returncode != 0:
        return fail(f"log_check: structured log tests failed (exit_code={result.returncode})")
    return pass_("log_check: JSON log fields (event/trace_id/duration_ms) verified")


if __name__ == "__main__":
    raise SystemExit(main())
