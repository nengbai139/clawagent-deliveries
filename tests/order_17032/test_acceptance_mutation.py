"""订单 17032 验收标准 3：容量断言经变异测试验证并附结果报告。"""
from __future__ import annotations

from pathlib import Path

from harbor_ecom_perf.grader.checks.mutation_check import DEFAULT_REPORT, run_mutation_check

HARBOR = Path(__file__).resolve().parents[2] / "harbor_ecom_perf"


def test_acceptance3_mutation_check_kills_all_and_report_complete(tmp_path):
    report_path = tmp_path / "mutation_report.md"
    result = run_mutation_check(report_path)
    assert result["passed"] is True
    assert result["survived"] == 0
    assert result["killed"] >= 10
    assert result["equivalent"] >= 1
    assert result["total"] == result["killed"] + result["equivalent"] + result["survived"]

    generated = report_path.read_text(encoding="utf-8")
    committed = (HARBOR / "mutation_test" / "report.md").read_text(encoding="utf-8")
    for text in (generated, committed):
        for header in ["变异算子", "位置", "状态", "等价理由"]:
            assert header in text
        assert "Unhandled survivors: 0" in text
        assert "| M01 |" in text and "| M11 |" in text
        assert "| survived |" not in text
        assert "equivalent" in text
    assert "Mathematical" not in committed  # report is written in Chinese rationale style

    committed_summary = [line for line in committed.splitlines() if line.startswith("- Mutants:")]
    generated_summary = [line for line in generated.splitlines() if line.startswith("- Mutants:")]
    assert committed_summary == generated_summary == [
        "- Mutants: 11 total, 10 killed, 1 equivalent, 0 survived"
    ]
    assert DEFAULT_REPORT.name == "report.md"


def test_acceptance3_capacity_unit_suite_mirrors_mutation_cases():
    """The committed pytest suite for capacity_check.py must exist and cover boundaries."""
    suite = (HARBOR / "tests" / "test_capacity_check.py").read_text(encoding="utf-8")
    for function in [
        "test_error_rate_formula_and_empty_round",
        "test_trimmed_median_odd_and_even",
        "test_evaluate_rounds_boundaries_inclusive",
        "test_evaluate_rounds_any_metric_failure_fails",
        "test_evaluate_rounds_rejects_wrong_round_count",
        "test_parse_locust_stats_csv_aggregated_row",
        "test_capacity_check_has_no_hardcoded_thresholds",
    ]:
        assert f"def {function}" in suite
    for mutant_case in [
        "boundary_p95_inclusive",
        "boundary_rps_inclusive",
        "boundary_error_inclusive",
        "p95_over_limit_fails",
        "rps_below_min_fails",
        "error_above_limit_fails",
        "trimmed_median_even",
    ]:
        mutation_source = (HARBOR / "grader" / "checks" / "mutation_check.py").read_text(encoding="utf-8")
        assert f"def _case_{mutant_case}" in mutation_source
    assert "500.1" in suite and "799.9" in suite and "failures=1" in suite and "failures=2" in suite
