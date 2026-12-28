#!/usr/bin/env python3
"""判分入口。

用法：
    python grader/grade.py --reference --backend sqlite    # 参考解应全通过（退出码 0）
    python grader/grade.py --empty --backend sqlite        # 空提交应失败（退出码 1）
    python grader/grade.py --submission workspace --backend sqlite
    python grader/grade.py --reference --round 1 --backend sqlite
    python grader/grade.py --reference --backend postgres --dsn postgresql://...

退出码：0 = 全部判例通过；1 = 存在失败判例；2 = 参数/环境错误。
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from grader.checks.runner import ROOT, CheckResult, run_checks


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="电商交易多轮演进 Harbor 判分器")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--reference", action="store_true", help="判分参考解 reference/")
    target.add_argument("--empty", action="store_true", help="判分空提交（应失败）")
    target.add_argument("--submission", type=Path, help="判分子目录（含 migrations/ 与 api/）")
    parser.add_argument(
        "--backend",
        choices=("sqlite", "postgres"),
        default="sqlite",
        help="sqlite = 无 Docker 时的同构兜底；postgres = 需 --dsn",
    )
    parser.add_argument("--dsn", default=None, help="PostgreSQL 管理员 DSN（需 CREATEDB 权限）")
    parser.add_argument(
        "--round",
        type=int,
        choices=(1, 2, 3),
        default=3,
        help="只运行第 1..N 轮的判例子集（迁移仍全部应用）",
    )
    parser.add_argument("--json", action="store_true", dest="as_json", help="输出 JSON 报告")
    return parser.parse_args(argv)


def _print_report(results: list[CheckResult], target_label: str) -> None:
    for result in results:
        status = "PASS" if result.passed else "FAIL"
        print(f"{status} [{result.name}] round={result.round} {result.detail}")
    passed = sum(1 for item in results if item.passed)
    failed = len(results) - passed
    verdict = "PASS" if failed == 0 else "FAIL"
    print(
        f"TARGET={target_label} TOTAL={len(results)} PASSED={passed} FAILED={failed} RESULT={verdict}"
    )


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    if args.backend == "postgres" and not args.dsn:
        print("ERROR: --backend postgres requires --dsn", file=sys.stderr)
        return 2

    temp_dir: tempfile.TemporaryDirectory[str] | None = None
    try:
        if args.reference:
            submission_dir = ROOT / "reference"
            target_label = "reference"
        elif args.empty:
            temp_dir = tempfile.TemporaryDirectory(prefix="harbor-empty-submission-")
            submission_dir = Path(temp_dir.name)
            target_label = "empty"
        else:
            submission_dir = Path(args.submission).resolve()
            target_label = submission_dir.name

        if not submission_dir.is_dir():
            print(f"ERROR: submission directory not found: {args.submission}", file=sys.stderr)
            return 2

        results = run_checks(
            submission_dir,
            backend_kind=args.backend,
            admin_dsn=args.dsn,
            max_round=args.round,
        )
    except Exception as exc:  # 环境/参数级错误
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    finally:
        if temp_dir is not None:
            temp_dir.cleanup()

    if args.as_json:
        payload = {
            "target": target_label,
            "backend": args.backend,
            "round": args.round,
            "checks_total": len(results),
            "checks_passed": sum(1 for item in results if item.passed),
            "checks_failed": sum(1 for item in results if not item.passed),
            "passed": all(item.passed for item in results),
            "checks": [
                {
                    "name": item.name,
                    "round": item.round,
                    "passed": item.passed,
                    "detail": item.detail,
                }
                for item in results
            ],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        _print_report(results, target_label)
    return 0 if all(item.passed for item in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
