"""端到端验证：参考解全绿 + 空提交失败断言数 >= 10 + 断言总数 >= 15。

会重置当前 EMR 数据库两次（空提交一次、参考解一次），最终停在参考解恢复后的状态。
结果写入 audit/verification_summary.json 并打印摘要。
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import config
import db
import prepare_task
import reference_solution


def count_assert_statements(path: Path) -> int:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return sum(1 for node in ast.walk(tree) if isinstance(node, ast.Assert))


def run_grader(solution_mode: str, env_extra: dict[str, str] | None = None) -> dict[str, object]:
    root = config.HARBOR_ROOT
    with tempfile.NamedTemporaryFile(suffix=".xml", delete=False) as tmp:
        junit_path = Path(tmp.name)
    env = dict(os.environ)
    env["EMR_HARBOR_ROOT"] = str(root)
    env["EMR_SOLUTION"] = solution_mode
    if env_extra:
        env.update(env_extra)
    started = time.time()
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "tests/test_grader.py",
            "-q",
            "--tb=no",
            "-p",
            "no:cacheprovider",
            f"--junitxml={junit_path}",
        ],
        cwd=root,
        env=env,
        text=True,
        capture_output=True,
    )
    elapsed = round(time.time() - started, 3)
    tests = failures = errors = skipped = 0
    failed_names: list[str] = []
    passed_names: list[str] = []
    if junit_path.exists():
        try:
            tree = ET.parse(junit_path)
            suite = tree.getroot()
            if suite.tag == "testsuites":
                suite = suite.find("testsuite")
            tests = int(suite.attrib.get("tests", 0))
            failures = int(suite.attrib.get("failures", 0))
            errors = int(suite.attrib.get("errors", 0))
            skipped = int(suite.attrib.get("skipped", 0))
            for case in suite.findall("testcase"):
                name = case.attrib.get("name", "")
                if case.find("failure") is not None or case.find("error") is not None:
                    failed_names.append(name)
                elif case.find("skipped") is None:
                    passed_names.append(name)
        finally:
            junit_path.unlink(missing_ok=True)
    passed = tests - failures - errors - skipped
    return {
        "returncode": proc.returncode,
        "tests": tests,
        "passed": passed,
        "failed": failures + errors,
        "failures": failures,
        "errors": errors,
        "skipped": skipped,
        "failed_test_names": failed_names,
        "passed_test_names": passed_names,
        "elapsed_seconds": elapsed,
        "summary_line": (proc.stdout.strip().splitlines() or [""])[-1],
        "stderr_tail": proc.stderr.strip().splitlines()[-3:] if proc.stderr else [],
    }


def kill_stale(dsn: str | None = None) -> dict[str, object] | None:
    try:
        return db.terminate_sessions(config.LOCK_APP_NAME, dsn)
    except Exception:
        return None


def verify(dsn: str | None = None) -> dict[str, object]:
    started = time.time()
    assert_count = count_assert_statements(config.HARBOR_ROOT / "tests" / "test_grader.py")

    # 1) 空提交：只准备故障现场，不做任何修复
    prep_empty = prepare_task.prepare(dsn, spawn_lock_holder=True)
    empty_result = run_grader("empty")
    kill_stale(dsn)

    # 2) 参考解：重新准备现场并执行参考解
    prep_ref = prepare_task.prepare(dsn, spawn_lock_holder=True)
    ref_started = time.time()
    ref = reference_solution.solve(dsn)
    ref_elapsed = round(time.time() - ref_started, 3)
    ref_result = run_grader("reference")

    ok = (
        ref_result["returncode"] == 0
        and ref_result["failed"] == 0
        and ref_result["tests"] >= 15
        and assert_count >= 15
        and empty_result["returncode"] != 0
        and empty_result["failed"] >= 10
    )
    summary = {
        "ok": ok,
        "assert_statements_in_test_grader": assert_count,
        "grader_tests_total": ref_result["tests"],
        "empty_submission": empty_result,
        "reference_solution": {
            "terminated_sessions": ref["terminated"],
            "recover_statements": ref["recover_statements"],
            "post_recovery_counts": ref["summary"],
            "solve_elapsed_seconds": ref_elapsed,
            "grader": ref_result,
        },
        "prepare": {
            "empty": {
                "init_statements": prep_empty["init_statements"],
                "seeded": prep_empty["seeded"],
                "prepare_seconds": prep_empty["prepare_seconds"],
            },
            "reference": {
                "init_statements": prep_ref["init_statements"],
                "seeded": prep_ref["seeded"],
                "prepare_seconds": prep_ref["prepare_seconds"],
            },
        },
        "total_elapsed_seconds": round(time.time() - started, 3),
    }
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="端到端验证 EMR 任务环境")
    parser.add_argument("--dsn", default=None)
    parser.add_argument(
        "--json-out",
        default=str(config.HARBOR_ROOT / "audit" / "verification_summary.json"),
    )
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    summary = verify(args.dsn)
    out_path = Path(args.json_out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if not args.quiet:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print(
            f"ok={summary['ok']} tests={summary['grader_tests_total']} "
            f"asserts={summary['assert_statements_in_test_grader']} "
            f"empty_failed={summary['empty_submission']['failed']} "
            f"reference_passed={summary['reference_solution']['grader']['passed']}"
        )
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
