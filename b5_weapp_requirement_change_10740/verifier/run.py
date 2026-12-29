#!/usr/bin/env python3
"""判分入口：对 submission 叠加 workspace 后跑 verifier 断言，输出 status/score/details。

默认跑 3 轮（B5_VERIFIER_ROUNDS 可调），每个断言取 3 轮通过情况的中位数作为最终判定，
耗时报中位数。空提交（workspace 初始态）得 0 分；参考解得满分。
"""
import argparse
import json
import statistics
import sys
import time
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
if str(PACKAGE_ROOT) not in sys.path:
    sys.path.insert(0, str(PACKAGE_ROOT))

from verifier import checks  # noqa: E402
from verifier.config import load_config  # noqa: E402


def build_parser():
    parser = argparse.ArgumentParser(description="B5 微信小程序需求变更 verifier")
    parser.add_argument("--submission", default="workspace", help="提交目录（默认 workspace；相对包根目录）")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    parser.add_argument("--rounds", type=int, default=None, help="覆盖 B5_VERIFIER_ROUNDS")
    parser.add_argument("--now", type=int, default=None, help="覆盖 B5_VERIFIER_NOW")
    parser.add_argument("--node", default=None, help="覆盖 B5_VERIFIER_NODE")
    parser.add_argument("--timeout", type=int, default=None, help="覆盖 B5_VERIFIER_TIMEOUT_SECONDS")
    return parser


def aggregate_rounds(round_results, round_durations):
    final_details = []
    total_checks = len(round_results[0])
    for index in range(total_checks):
        entries = [round_checks[index] for round_checks in round_results]
        name = entries[0]["name"]
        kind = entries[0]["kind"]
        passed_flags = [1.0 if entry["passed"] else 0.0 for entry in entries]
        final_passed = statistics.median(passed_flags) >= 0.5
        durations = [entry["duration_ms"] for entry in entries]
        if final_passed:
            message = "ok"
        else:
            failing = [entry["message"] for entry in entries if not entry["passed"] and entry["message"]]
            message = failing[0] if failing else "failed"
        final_details.append(
            {
                "name": name,
                "kind": kind,
                "passed": final_passed,
                "message": message,
                "median_duration_ms": round(statistics.median(durations), 2),
                "rounds_passed": int(sum(passed_flags)),
            }
        )
    requirement = [item for item in final_details if item["kind"] == "requirement"]
    regression = [item for item in final_details if item["kind"] == "regression"]
    requirement_passed = sum(1 for item in requirement if item["passed"])
    regression_passed = sum(1 for item in regression if item["passed"])
    score = 100.0 if requirement_passed == len(requirement) else round(
        100.0 * requirement_passed / len(requirement), 2
    )
    status = "pass" if (
        requirement_passed == len(requirement) and regression_passed == len(regression)
    ) else "fail"
    return {
        "status": status,
        "score": score,
        "requirement_passed": requirement_passed,
        "requirement_total": len(requirement),
        "regression_passed": regression_passed,
        "regression_total": len(regression),
        "rounds": len(round_results),
        "round_durations_ms": round_durations,
        "median_round_duration_ms": round(statistics.median(round_durations), 2),
        "details": final_details,
    }


def run_verifier(submission="workspace", rounds=None, now=None, node=None, timeout=None):
    cfg = load_config()
    if rounds is not None:
        cfg["rounds"] = int(rounds)
    if now is not None:
        cfg["now"] = int(now)
    if node is not None:
        cfg["node"] = node
    if timeout is not None:
        cfg["timeout"] = int(timeout)
    if cfg["rounds"] < 1:
        raise ValueError("--rounds 必须 >= 1")
    round_results = []
    round_durations = []
    with checks.prepared_submission(submission) as workdir:
        for _ in range(cfg["rounds"]):
            started = time.perf_counter()
            results, _summary = checks.evaluate(
                workdir, now=cfg["now"], node=cfg["node"], timeout=cfg["timeout"]
            )
            round_durations.append(round((time.perf_counter() - started) * 1000.0, 2))
            round_results.append(results)
    payload = aggregate_rounds(round_results, round_durations)
    payload["submission"] = str(submission)
    payload["config"] = cfg
    return payload


def main(argv=None):
    args = build_parser().parse_args(argv)
    payload = run_verifier(
        submission=args.submission,
        rounds=args.rounds,
        now=args.now,
        node=args.node,
        timeout=args.timeout,
    )
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print("status=%s score=%s requirement=%s/%s regression=%s/%s rounds=%s median_round_ms=%s" % (
            payload["status"],
            payload["score"],
            payload["requirement_passed"],
            payload["requirement_total"],
            payload["regression_passed"],
            payload["regression_total"],
            payload["rounds"],
            payload["median_round_duration_ms"],
        ))
        for item in payload["details"]:
            mark = "PASS" if item["passed"] else "FAIL"
            print("  [%s] %s (%s) %s" % (mark, item["name"], item["kind"], "" if item["passed"] else item["message"]))
    return 0 if payload["status"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
