"""Unit tests for the pure capacity rules (also the mutation-check case suite)."""
from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

HARBOR_ROOT = Path(__file__).resolve().parents[1]
if str(HARBOR_ROOT) not in sys.path:
    sys.path.insert(0, str(HARBOR_ROOT))

from grader.checks.capacity_check import (  # noqa: E402
    RoundSample,
    Thresholds,
    error_rate_pct,
    evaluate_rounds,
    parse_locust_stats_csv,
    trimmed_median,
)


def _five(**overrides):
    values = {"requests": 1000, "failures": 0, "p95_ms": 100.0, "rps": 1000.0}
    values.update(overrides)
    return [RoundSample(**values) for _ in range(5)]


def _thresholds(**overrides):
    values = {"p95_ms_limit": 500.0, "rps_min": 800.0, "error_rate_max_pct": 0.1, "rounds": 5}
    values.update(overrides)
    return Thresholds(**values)


def test_error_rate_formula_and_empty_round():
    assert error_rate_pct(200, 1) == 0.5
    assert error_rate_pct(1000, 1) == 0.1
    assert error_rate_pct(0, 0) == 100.0


def test_trimmed_median_odd_and_even():
    assert trimmed_median([10.0, 1.0, 2.0, 3.0, 4.0]) == 3.0
    assert trimmed_median([1.0, 2.0, 3.0, 4.0]) == 2.5


@pytest.mark.parametrize(
    "samples,expected",
    [
        (_five(p95_ms=500.0), True),
        (_five(rps=800.0), True),
        (_five(failures=1), True),
        (_five(p95_ms=500.1), False),
        (_five(rps=799.9), False),
        (_five(failures=2), False),
    ],
)
def test_evaluate_rounds_boundaries_inclusive(samples, expected):
    assert evaluate_rounds(samples, _thresholds())["passed"] is expected


def test_evaluate_rounds_any_metric_failure_fails():
    samples = _five()
    samples[0] = RoundSample(1000, 0, 900.0, 1000.0)
    samples[1] = RoundSample(1000, 0, 900.0, 1000.0)
    samples[2] = RoundSample(1000, 0, 900.0, 1000.0)
    result = evaluate_rounds(samples, _thresholds())
    assert result["passed"] is False
    assert result["aggregate"]["p95_ms"]["passed"] is False


def test_evaluate_rounds_rejects_wrong_round_count():
    with pytest.raises(ValueError):
        evaluate_rounds(_five()[:4], _thresholds())
    with pytest.raises(ValueError):
        evaluate_rounds(_five() + [RoundSample(1, 0, 1, 1)], _thresholds())


def test_parse_locust_stats_csv_aggregated_row():
    content = (
        "Type,Name,Request Count,Failure Count,Median Response Time,Average Response Time,"
        "Min Response Time,Max Response Time,Average Content Size,Requests/s,Failures/s,"
        "50%,66%,75%,80%,90%,95%,99%,100%\n"
        "POST,POST /api/orders,5,5,999,999,999,999,0,1.0,1.0,999,999,999,999,999,999,999,999\n"
        ",Aggregated,1000,1,120,130,10,400,100,1000.0,1.0,110,120,130,140,160,180,220,400\n"
    )
    sample = parse_locust_stats_csv(content)
    assert sample == RoundSample(requests=1000, failures=1, p95_ms=180.0, rps=1000.0)


def test_capacity_check_has_no_hardcoded_thresholds():
    source = (HARBOR_ROOT / "grader" / "checks" / "capacity_check.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    forbidden = {500, 500.0, 800, 800.0, 0.1, 100, 100.0}
    found = []
    for func in tree.body:
        if isinstance(func, ast.FunctionDef) and func.name == "evaluate_rounds":
            for node in ast.walk(func):
                if (
                    isinstance(node, ast.Constant)
                    and isinstance(node.value, (int, float))
                    and not isinstance(node.value, bool)
                    and node.value in forbidden
                ):
                    found.append(node.value)
    assert found == []
