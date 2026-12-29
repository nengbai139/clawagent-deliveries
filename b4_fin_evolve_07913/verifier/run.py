#!/usr/bin/env python3
"""财务中台跨模块功能演进 · 判分入口。

用法：
    python verifier/run.py                    # 校验空提交 0 分、参考解 100 分
    python verifier/run.py --candidate DIR    # 给任意候选目录打分（含 migrations/ 与 src/）
    pytest verifier/run.py -v                 # 同一套断言的 pytest 形式
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
if str(PACKAGE_ROOT) not in sys.path:
    sys.path.insert(0, str(PACKAGE_ROOT))

from verifier import scoring


def _print_report(label: str, report: dict) -> None:
    print(f"================ {label} ================")
    for name in scoring.CHECK_SEQUENCE:
        item = report["checks"][name]
        status = "PASS" if item["passed"] else "FAIL"
        print(f"{status} [{name}]: {json.dumps(item['detail'], ensure_ascii=False, default=str)}")
    print(
        f"{label} SUMMARY: score={report['score']}/100 "
        f"passed_checks={report['passed_checks']}/{report['total_checks']} "
        f"passed={report['passed']}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="财务中台跨模块功能演进判分器")
    parser.add_argument("--candidate", help="候选目录（含 migrations/ 与 src/）")
    parser.add_argument("--db-url", default=None, help="覆盖 B4FIN_DATABASE_URL")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)

    if args.candidate:
        report = scoring.score_candidate(Path(args.candidate), db_url=args.db_url)
        if args.json:
            print(json.dumps(report, ensure_ascii=False, default=str))
        else:
            _print_report(f"candidate:{args.candidate}", report)
        return 0 if report["passed"] else 1

    workspace_report = scoring.score_workspace(db_url=args.db_url)
    reference_report = scoring.score_reference(db_url=args.db_url)
    if args.json:
        print(
            json.dumps(
                {"workspace": workspace_report, "reference": reference_report},
                ensure_ascii=False,
                default=str,
            )
        )
    else:
        _print_report("empty_submission", workspace_report)
        _print_report("reference_solution", reference_report)
    ok = workspace_report["score"] == 0 and reference_report["score"] == 100
    if not args.json:
        print("VERIFIER PASS" if ok else "VERIFIER FAIL")
    return 0 if ok else 1


# ---- pytest 形式（pytest verifier/run.py -v）----
def test_reference_solution_scores_full_marks():
    report = scoring.score_reference()
    assert report["score"] == 100, report
    assert report["passed"] is True
    assert all(item["passed"] for item in report["checks"].values()), report


def test_empty_submission_scores_zero():
    report = scoring.score_workspace()
    assert report["score"] == 0, report
    assert report["passed"] is False
    failed = [name for name, item in report["checks"].items() if not item["passed"]]
    assert set(failed) >= {"cross_module", "concurrency", "rollback"}, report


def test_scoring_outputs_per_check_details_for_four_checks():
    report = scoring.score_reference()
    assert set(report["checks"]) == set(scoring.CHECK_SEQUENCE)
    for name in scoring.CHECK_SEQUENCE:
        item = report["checks"][name]
        assert "passed" in item and isinstance(item["detail"], dict), item
        assert item["detail"], item
        if name == "concurrency":
            assert "p95_ms" in item["detail"] and "error_rate" in item["detail"]


if __name__ == "__main__":
    raise SystemExit(main())
