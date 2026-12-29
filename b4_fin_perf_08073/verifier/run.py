#!/usr/bin/env python3
"""财务中台 · 性能与容量工程 · 判分入口。

用法：
    python verifier/run.py                 # 空提交 0 分 + 参考解 100 分双路径校验
    python verifier/run.py --empty         # 只校验空提交（必须 0 分）
    python verifier/run.py --reference     # 只校验参考解（必须 100 分）
    python verifier/run.py --candidate DIR # 给任意候选目录打分（含 src/ 与 migrations/）
    pytest verifier/run.py -v              # 同一套断言的 pytest 形式
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
if str(PACKAGE_ROOT) not in sys.path:
    sys.path.insert(0, str(PACKAGE_ROOT))

from verifier import checks  # noqa: E402


def _print_report(label: str, report: dict) -> None:
    print(f"================ {label} ================")
    for name in checks.CHECK_SEQUENCE:
        item = report["checks"][name]
        status = "PASS" if item["passed"] else "FAIL"
        print(
            f"{status} [{name}]: "
            f"{json.dumps(item['detail'], ensure_ascii=False, default=str)}"
        )
    print(
        f"{label} SUMMARY: score={report['score']}/100 "
        f"passed_checks={report['passed_checks']}/{report['total_checks']} "
        f"passed={report['passed']}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="b4_fin_perf_08073 判分器")
    parser.add_argument("--empty", action="store_true", help="只校验空提交（必须 0 分）")
    parser.add_argument("--reference", action="store_true", help="只校验参考解（必须 100 分）")
    parser.add_argument("--candidate", help="候选目录（含 src/ 与 migrations/）")
    parser.add_argument("--db-url", default=None, help="覆盖 B4FIN_DATABASE_URL")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)

    if args.candidate:
        report = checks.score_candidate(Path(args.candidate), db_url=args.db_url)
        if args.json:
            print(json.dumps(report, ensure_ascii=False, default=str))
        else:
            _print_report(f"candidate:{args.candidate}", report)
        return 0 if report["passed"] else 1

    if args.empty:
        report = checks.score_workspace(db_url=args.db_url)
        if args.json:
            print(json.dumps(report, ensure_ascii=False, default=str))
        else:
            _print_report("empty_submission", report)
        return 0 if report["score"] == 0 else 1

    if args.reference:
        report = checks.score_reference(db_url=args.db_url)
        if args.json:
            print(json.dumps(report, ensure_ascii=False, default=str))
        else:
            _print_report("reference_solution", report)
        return 0 if report["score"] == 100 else 1

    workspace_report = checks.score_workspace(db_url=args.db_url)
    reference_report = checks.score_reference(db_url=args.db_url)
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
    report = checks.score_reference()
    assert report["score"] == 100, report
    assert report["passed"] is True
    assert all(item["passed"] for item in report["checks"].values()), report


def test_empty_submission_scores_zero():
    report = checks.score_workspace()
    assert report["score"] == 0, report
    assert report["passed"] is False
    failed = [
        name for name, item in report["checks"].items() if not item["passed"]
    ]
    assert len(failed) >= 3, report
    assert set(failed) >= {"migration", "concurrency", "perf", "cache"}, report


def test_scoring_ignores_directory_names_anti_hardcode(tmp_path):
    empty_named_reference = tmp_path / "reference_solution"
    shutil.copytree(PACKAGE_ROOT / "workspace", empty_named_reference)
    empty_report = checks.score_candidate(empty_named_reference)
    assert empty_report["score"] == 0, empty_report

    reference_named_workspace = tmp_path / "workspace"
    shutil.copytree(PACKAGE_ROOT / "workspace", reference_named_workspace)
    shutil.copytree(
        PACKAGE_ROOT / "reference_solution",
        reference_named_workspace,
        dirs_exist_ok=True,
    )
    reference_report = checks.score_candidate(reference_named_workspace)
    assert reference_report["score"] == 100, reference_report


if __name__ == "__main__":
    raise SystemExit(main())
