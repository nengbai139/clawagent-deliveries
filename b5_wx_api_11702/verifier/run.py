#!/usr/bin/env python3
"""运行 7 条 verifier 检查并输出评分。

用法（在 b5_wx_api_11702/ 下）：
    python verifier/run.py                        # 默认评估参考解
    python verifier/run.py --candidate workspace  # 评估初始 workspace（空提交）
    python verifier/run.py --candidate /path/to/solution --json report.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
if str(PACKAGE_ROOT) not in sys.path:
    sys.path.insert(0, str(PACKAGE_ROOT))

from verifier import checks, mock_client  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="B5 会员等级查询接口联调 verifier")
    parser.add_argument(
        "--candidate",
        default=os.environ.get("B5_CANDIDATE_DIR", str(mock_client.REFERENCE_DIR)),
        help="候选解目录（默认 reference_solution；workspace 表示空提交）",
    )
    parser.add_argument("--json", dest="json_path", default=None, help="写出 JSON 报告")
    parser.add_argument("--verbose", action="store_true", help="打印每条检查的 metrics")
    args = parser.parse_args(argv)

    candidate = Path(args.candidate).resolve()
    try:
        display_candidate = str(candidate.relative_to(PACKAGE_ROOT))
    except ValueError:
        display_candidate = str(args.candidate)
    print(f"CANDIDATE: {display_candidate}")
    outcomes, score = checks.run_all_checks(candidate)

    report_checks = []
    for outcome in outcomes:
        status = "PASS" if outcome.passed else "FAIL"
        print(f"[{status}] {outcome.name}: {outcome.detail}")
        if args.verbose and outcome.metrics:
            print(json.dumps(outcome.metrics, ensure_ascii=False, sort_keys=True))
        report_checks.append(
            {
                "name": outcome.name,
                "passed": outcome.passed,
                "detail": outcome.detail,
                "metrics": outcome.metrics,
            }
        )

    passed = sum(1 for outcome in outcomes if outcome.passed)
    print(
        f"SCORE: {score}/100 ({passed}/{len(outcomes)} checks passed; "
        "全部 7 条通过才计 100 分)"
    )
    report = {
        "candidate": display_candidate,
        "score": score,
        "max_score": 100,
        "passed_checks": passed,
        "total_checks": len(outcomes),
        "checks": report_checks,
    }
    if args.json_path:
        Path(args.json_path).write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return 0 if score == 100 else 1


if __name__ == "__main__":
    raise SystemExit(main())
