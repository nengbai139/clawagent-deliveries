#!/usr/bin/env python3
"""校验指标：错误率 = 失败批次/总批次，P95 按升序第 95 百分位（nearest-rank）。"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import ensure_database, fail, pass_, run_pytest  # noqa: E402

TEST_TARGETS = ["tests/test_observe_metrics.py", "tests/test_reconcile_metrics.py"]


def main() -> int:
    try:
        ensure_database()
    except Exception as exc:
        return fail(f"metrics_check: database not reachable: {exc}")
    result = run_pytest(TEST_TARGETS)
    if result.returncode != 0:
        return fail(f"metrics_check: metrics tests failed (exit_code={result.returncode})")
    return pass_("metrics_check: error_rate and P95 metrics verified")


if __name__ == "__main__":
    raise SystemExit(main())
