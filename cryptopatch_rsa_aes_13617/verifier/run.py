#!/usr/bin/env python3
"""Verifier entry point for task #13617 (cryptopatch-lib security patching).

Examples
--------
    python verifier/run.py                      # empty submission (vulnerable workspace) -> 0
    python verifier/run.py --solution reference_solution   # reference solution -> 100
    python verifier/run.py --submission /path/to/patch_dir --rounds 5
    python verifier/run.py --rubric-only        # print rubric dimensions / checks / points
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import checks  # noqa: E402


def print_rubric(rubric: dict) -> None:
    scoring = rubric["scoring"]
    print(f"rubric task_id={rubric['task_id']} total_points={scoring['total_points']}")
    print(f"{'dimension':<16} {'check':<26} {'points':>6}  {'impl':<46} rules")
    print("-" * 120)
    for row in checks.rubric_table(rubric):
        print(
            f"{row['dimension']:<16} {row['check']:<26} {row['points']:>6}  "
            f"{row['impl']:<46} {row['rules']}"
        )
    dims = rubric["dimensions"]
    total = sum(d["max_points"] for d in dims)
    print("-" * 120)
    for d in dims:
        print(
            f"dimension {d['key']}: max_points={d['max_points']} "
            f"pass_threshold={d['pass_threshold']} ({d['title']})"
        )
    print(
        f"sum(max_points)={total} expected={scoring['total_points']} "
        f"pass_threshold={scoring['pass_threshold']} comparator={scoring['comparator']}"
    )
    print("blocking_criteria:")
    for crit in rubric["blocking_criteria"]:
        print(f"  - {crit['id']}: {crit['description']}")


def print_report(report: dict) -> None:
    print(
        f"== cryptopatch-lib verifier (task #{report['task_id']}) "
        f"label={report['label']} rounds={report['rounds']} =="
    )
    print(f"{'dimension':<16} {'title':<10} {'score':>5} {'max':>4} {'threshold':>9}  status")
    print("-" * 70)
    for key, dim in report["dimensions"].items():
        status = "PASS" if dim["passed_threshold"] else "FAIL"
        print(
            f"{key:<16} {dim['title']:<10} {dim['score']:>5} "
            f"{dim['max_points']:>4} {dim['pass_threshold']:>9}  {status}"
        )
    print("-" * 70)
    print(
        f"raw_total={report['raw_total']} total={report['total']} "
        f"pass_threshold={report['pass_threshold']} "
        f"blocking={'PASS' if report['blocking_passed'] else 'FAIL'} "
        f"passed={report['passed']} error_rate={report['error_rate']:.4f}"
    )
    print("blocking criteria:")
    for crit in report["blocking"]:
        flag = "PASS" if crit["passed"] else "FAIL"
        print(f"  [{flag}] {crit['id']}: {crit['detail']}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Verifier for task #13617")
    parser.add_argument("--submission", help="directory with patched workspace files")
    parser.add_argument(
        "--solution",
        help="directory with solution files (e.g. reference_solution)",
    )
    parser.add_argument(
        "--overlay-json",
        help="JSON file mapping relative workspace paths to file contents",
    )
    parser.add_argument("--rounds", type=int, default=None, help="rounds per test item (default 5)")
    parser.add_argument("--rubric-only", action="store_true", help="print rubric definition")
    parser.add_argument("--json-out", help="write machine-readable report to this path")
    parser.add_argument(
        "--require-pass",
        action="store_true",
        help="exit non-zero when the submission does not pass",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    rubric = checks.load_rubric()
    if args.rubric_only:
        print_rubric(rubric)
        return 0

    sources = [
        name
        for name, value in (
            ("--submission", args.submission),
            ("--solution", args.solution),
            ("--overlay-json", args.overlay_json),
        )
        if value
    ]
    if len(sources) > 1:
        print(f"error: use only one of {', '.join(sources)}", file=sys.stderr)
        return 2

    if args.solution:
        overlay = checks.overlay_from_dir(Path(args.solution))
        label = f"solution:{args.solution}"
    elif args.submission:
        overlay = checks.overlay_from_dir(Path(args.submission))
        label = f"submission:{args.submission}"
    elif args.overlay_json:
        overlay = checks.overlay_from_json(Path(args.overlay_json))
        label = f"overlay:{args.overlay_json}"
    else:
        overlay = {}
        label = "empty-submission"

    report = checks.evaluate(overlay=overlay, rounds=args.rounds, label=label)
    print_report(report)
    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    if args.require_pass and not report["passed"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
