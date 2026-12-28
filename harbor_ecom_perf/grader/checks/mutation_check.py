#!/usr/bin/env python3
"""Mutation check for grader/checks/capacity_check.py.

Applies explicit source-level mutants to the pure capacity-assertion logic in
capacity_check.py, runs a boundary-value case suite against each mutant, and
writes mutation_test/report.md. Exit code 0 only when every mutant is either
killed or documented as semantically equivalent (no unhandled survivors).
"""
from __future__ import annotations

import argparse
import importlib.util
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Tuple

ROOT = Path(__file__).resolve().parents[2]
TARGET_FILE = ROOT / "grader" / "checks" / "capacity_check.py"
DEFAULT_REPORT = ROOT / "mutation_test" / "report.md"


@dataclass(frozen=True)
class Mutant:
    mutant_id: str
    operator: str
    location: str
    original: str
    mutated: str
    expectation: str  # "killed" or "equivalent"
    rationale: str = ""


MUTANTS: List[Mutant] = [
    Mutant(
        "M01",
        "ROR",
        "evaluate_rounds: p95_ms boundary",
        "p95_ms <= thresholds.p95_ms_limit",
        "p95_ms < thresholds.p95_ms_limit",
        "killed",
    ),
    Mutant(
        "M02",
        "ROR",
        "evaluate_rounds: throughput_rps boundary",
        "throughput_rps >= thresholds.rps_min",
        "throughput_rps > thresholds.rps_min",
        "killed",
    ),
    Mutant(
        "M03",
        "ROR",
        "evaluate_rounds: error_rate boundary",
        "error_rate <= thresholds.error_rate_max_pct",
        "error_rate < thresholds.error_rate_max_pct",
        "killed",
    ),
    Mutant(
        "M04",
        "AOR",
        "error_rate_pct: percentage scaling",
        "return (failures / requests) * 100.0",
        "return failures / requests",
        "killed",
    ),
    Mutant(
        "M05",
        "CR",
        "error_rate_pct: empty-round guard",
        "if requests <= 0:\n        return 100.0",
        "if requests <= 0:\n        return 0.0",
        "killed",
    ),
    Mutant(
        "M06",
        "LCR",
        "trimmed_median: trim both extremes",
        "trimmed = ordered[1:-1]",
        "trimmed = ordered[1:]",
        "killed",
    ),
    Mutant(
        "M07",
        "AOR",
        "trimmed_median: even-count average divisor",
        "(trimmed[middle - 1] + trimmed[middle]) / 2.0",
        "(trimmed[middle - 1] + trimmed[middle]) / 3.0",
        "killed",
    ),
    Mutant(
        "M08",
        "LCR",
        "evaluate_rounds: combine metric verdicts",
        "passed = all(entry[\"passed\"] for entry in checks.values())",
        "passed = any(entry[\"passed\"] for entry in checks.values())",
        "killed",
    ),
    Mutant(
        "M09",
        "ROR",
        "evaluate_rounds: round-count guard",
        "if len(samples) != thresholds.rounds:",
        "if len(samples) < thresholds.rounds:",
        "killed",
    ),
    Mutant(
        "M10",
        "EQL",
        "parse_locust_stats_csv: Aggregated row selector",
        "row.get(\"Name\") == \"Aggregated\"",
        "row.get(\"Name\") != \"Aggregated\"",
        "killed",
    ),
    Mutant(
        "M11",
        "LCR",
        "trimmed_median: trim both extremes (equivalent)",
        "trimmed = ordered[1:-1]",
        "trimmed = ordered",
        "equivalent",
        "删除首尾各一个元素不改变中位数（奇数取中间项、偶数取中间两项均值），"
        "因此在任意输入长度下与原实现语义等价；保留原写法是为了显式对齐 TASK.md "
        "“去掉最高与最低取中间 3 轮中位数”的表述。",
    ),
]

SAMPLE_CSV = """Type,Name,Request Count,Failure Count,Median Response Time,Average Response Time,Min Response Time,Max Response Time,Average Content Size,Requests/s,Failures/s,50%,66%,75%,80%,90%,95%,99%,100%
POST,POST /api/orders,5,5,999,999,999,999,0,1.0,1.0,999,999,999,999,999,999,999,999
, Aggregated,1000,1,120,130,10,400,100,1000.0,1.0,110,120,130,140,160,180,220,400
""".replace(", Aggregated", ",Aggregated")


def _round(module, requests: int, failures: int, p95_ms: float, rps: float):
    return module.RoundSample(requests=requests, failures=failures, p95_ms=p95_ms, rps=rps)


def _thresholds(module, p95=500.0, rps=800.0, err=0.1, rounds=5):
    return module.Thresholds(p95_ms_limit=p95, rps_min=rps, error_rate_max_pct=err, rounds=rounds)


def _five(module, p95=100.0, rps=1000.0, requests=1000, failures=0):
    return [_round(module, requests, failures, p95, rps) for _ in range(5)]


def _case_boundary_p95_inclusive(module):
    result = module.evaluate_rounds(_five(module, p95=500.0), _thresholds(module))
    assert result["passed"] is True, result


def _case_boundary_rps_inclusive(module):
    result = module.evaluate_rounds(_five(module, rps=800.0), _thresholds(module))
    assert result["passed"] is True, result


def _case_boundary_error_inclusive(module):
    result = module.evaluate_rounds(_five(module, requests=1000, failures=1), _thresholds(module))
    assert result["passed"] is True, result


def _case_p95_over_limit_fails(module):
    result = module.evaluate_rounds(_five(module, p95=500.1), _thresholds(module))
    assert result["passed"] is False, result


def _case_rps_below_min_fails(module):
    result = module.evaluate_rounds(_five(module, rps=799.9), _thresholds(module))
    assert result["passed"] is False, result


def _case_error_above_limit_fails(module):
    result = module.evaluate_rounds(_five(module, requests=1000, failures=2), _thresholds(module))
    assert result["passed"] is False, result


def _case_error_rate_formula(module):
    assert module.error_rate_pct(200, 1) == 0.5
    assert module.error_rate_pct(0, 0) == 100.0


def _case_trimmed_median_odd(module):
    assert module.trimmed_median([10.0, 1.0, 2.0, 3.0, 4.0]) == 3.0


def _case_trimmed_median_even(module):
    assert module.trimmed_median([1.0, 2.0, 3.0, 4.0]) == 2.5


def _case_round_count_rejected(module):
    for bad_count in (4, 6):
        samples = _five(module)[:bad_count]
        if bad_count == 6:
            samples = samples + [_round(module, 1, 0, 1, 1)]
        try:
            module.evaluate_rounds(samples, _thresholds(module))
        except ValueError:
            continue
        raise AssertionError(f"expected ValueError for {bad_count} rounds")


def _case_parse_locust_csv(module):
    sample = module.parse_locust_stats_csv(SAMPLE_CSV)
    assert sample.requests == 1000
    assert sample.failures == 1
    assert sample.p95_ms == 180.0
    assert sample.rps == 1000.0


def _case_all_metrics_required(module):
    samples = _five(module)
    samples[0] = _round(module, 1000, 0, 900.0, 1000.0)
    samples[1] = _round(module, 1000, 0, 900.0, 1000.0)
    samples[2] = _round(module, 1000, 0, 900.0, 1000.0)
    result = module.evaluate_rounds(samples, _thresholds(module))
    assert result["passed"] is False, result


CASES: List[Tuple[str, Callable]] = [
    ("boundary_p95_inclusive", _case_boundary_p95_inclusive),
    ("boundary_rps_inclusive", _case_boundary_rps_inclusive),
    ("boundary_error_inclusive", _case_boundary_error_inclusive),
    ("p95_over_limit_fails", _case_p95_over_limit_fails),
    ("rps_below_min_fails", _case_rps_below_min_fails),
    ("error_above_limit_fails", _case_error_above_limit_fails),
    ("error_rate_formula", _case_error_rate_formula),
    ("trimmed_median_odd", _case_trimmed_median_odd),
    ("trimmed_median_even", _case_trimmed_median_even),
    ("round_count_rejected", _case_round_count_rejected),
    ("parse_locust_csv", _case_parse_locust_csv),
    ("all_metrics_required", _case_all_metrics_required),
]


def _load_module_from_source(source: str, name: str):
    with tempfile.TemporaryDirectory(prefix="mutant_") as tmp:
        path = Path(tmp) / f"{name}.py"
        path.write_text(source, encoding="utf-8")
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            raise RuntimeError("cannot load mutant module")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        return module


def _apply_mutant(source: str, mutant: Mutant) -> str:
    occurrences = source.count(mutant.original)
    if occurrences != 1:
        raise RuntimeError(
            f"{mutant.mutant_id}: expected exactly 1 occurrence of {mutant.original!r}, found {occurrences}"
        )
    return source.replace(mutant.original, mutant.mutated)


def run_mutation_check(report_path: Path = DEFAULT_REPORT) -> Dict[str, object]:
    source = TARGET_FILE.read_text(encoding="utf-8")
    rows = []
    unhandled_survivors = 0

    for mutant in MUTANTS:
        mutated_source = _apply_mutant(source, mutant)
        module = _load_module_from_source(mutated_source, f"capacity_mutant_{mutant.mutant_id.lower()}")
        killed_by = None
        for case_name, case in CASES:
            try:
                case(module)
            except Exception as exc:
                killed_by = f"{case_name} ({type(exc).__name__})"
                break
        if mutant.expectation == "equivalent":
            status = "equivalent"
            if killed_by is not None:
                status = "equivalent-but-killed"
                mutant_ok = True
            else:
                mutant_ok = True
        else:
            if killed_by is not None:
                status = "killed"
                mutant_ok = True
            else:
                status = "survived"
                mutant_ok = False
                unhandled_survivors += 1
        rows.append(
            {
                "id": mutant.mutant_id,
                "operator": mutant.operator,
                "location": mutant.location,
                "original": mutant.original,
                "mutated": mutant.mutated,
                "status": status,
                "killed_by": killed_by or "—",
                "rationale": mutant.rationale or "—",
                "ok": mutant_ok,
            }
        )
        # Remove the synthetic module from sys.modules to avoid cross-test leaks.
        sys.modules.pop(f"capacity_mutant_{mutant.mutant_id.lower()}", None)

    killed = sum(1 for row in rows if row["status"] == "killed")
    equivalent = sum(1 for row in rows if row["status"] == "equivalent")
    survived = sum(1 for row in rows if row["status"] == "survived")

    lines = [
        "# Mutation testing report — `grader/checks/capacity_check.py`",
        "",
        f"- Target: `harbor_ecom_perf/grader/checks/capacity_check.py`",
        f"- Case suite: {len(CASES)} boundary cases (mirrors `harbor_ecom_perf/tests/test_capacity_check.py`)",
        f"- Mutants: {len(rows)} total, {killed} killed, {equivalent} equivalent, {survived} survived",
        f"- Unhandled survivors: {unhandled_survivors}",
        f"- Verdict: {'PASS (no unhandled surviving mutants)' if unhandled_survivors == 0 else 'FAIL'}",
        "",
        "| ID | 变异算子 | 位置 | 原始 → 变异后 | 状态 | 杀死用例 | 等价理由 |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in rows:
        original_md = row["original"].replace("\n", "\\n").replace("|", "\\|")
        mutated_md = row["mutated"].replace("\n", "\\n").replace("|", "\\|")
        lines.append(
            f"| {row['id']} | {row['operator']} | {row['location']} | "
            f"`{original_md}` → `{mutated_md}` | {row['status']} | {row['killed_by']} | {row['rationale']} |"
        )
    lines += [
        "",
        "Operators: ROR = relational operator replacement, AOR = arithmetic operator replacement, "
        "CR = constant replacement, LCR = logical/conditional replacement, EQL = equality operator negation.",
        "",
        "Reproduce: `cd harbor_ecom_perf && python -m grader.checks.mutation_check`",
        "",
    ]
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return {
        "passed": unhandled_survivors == 0,
        "total": len(rows),
        "killed": killed,
        "equivalent": equivalent,
        "survived": survived,
        "report": str(report_path),
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Mutation check for capacity_check.py")
    parser.add_argument("--report", default=str(DEFAULT_REPORT))
    args = parser.parse_args(argv)
    result = run_mutation_check(Path(args.report))
    print(f"mutation_check: total={result['total']} killed={result['killed']} "
          f"equivalent={result['equivalent']} survived={result['survived']} passed={result['passed']}")
    report_display = Path(result["report"]).resolve()
    try:
        report_display = report_display.relative_to(Path.cwd().resolve())
    except ValueError:
        pass
    print(f"report: {report_display}")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
