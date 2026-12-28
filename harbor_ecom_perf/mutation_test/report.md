# Mutation testing report — `grader/checks/capacity_check.py`

- Target: `harbor_ecom_perf/grader/checks/capacity_check.py`
- Case suite: 12 boundary cases (mirrors `harbor_ecom_perf/tests/test_capacity_check.py`)
- Mutants: 11 total, 10 killed, 1 equivalent, 0 survived
- Unhandled survivors: 0
- Verdict: PASS (no unhandled surviving mutants)

| ID | 变异算子 | 位置 | 原始 → 变异后 | 状态 | 杀死用例 | 等价理由 |
| --- | --- | --- | --- | --- | --- | --- |
| M01 | ROR | evaluate_rounds: p95_ms boundary | `p95_ms <= thresholds.p95_ms_limit` → `p95_ms < thresholds.p95_ms_limit` | killed | boundary_p95_inclusive (AssertionError) | — |
| M02 | ROR | evaluate_rounds: throughput_rps boundary | `throughput_rps >= thresholds.rps_min` → `throughput_rps > thresholds.rps_min` | killed | boundary_rps_inclusive (AssertionError) | — |
| M03 | ROR | evaluate_rounds: error_rate boundary | `error_rate <= thresholds.error_rate_max_pct` → `error_rate < thresholds.error_rate_max_pct` | killed | boundary_error_inclusive (AssertionError) | — |
| M04 | AOR | error_rate_pct: percentage scaling | `return (failures / requests) * 100.0` → `return failures / requests` | killed | error_above_limit_fails (AssertionError) | — |
| M05 | CR | error_rate_pct: empty-round guard | `if requests <= 0:\n        return 100.0` → `if requests <= 0:\n        return 0.0` | killed | error_rate_formula (AssertionError) | — |
| M06 | LCR | trimmed_median: trim both extremes | `trimmed = ordered[1:-1]` → `trimmed = ordered[1:]` | killed | trimmed_median_odd (AssertionError) | — |
| M07 | AOR | trimmed_median: even-count average divisor | `(trimmed[middle - 1] + trimmed[middle]) / 2.0` → `(trimmed[middle - 1] + trimmed[middle]) / 3.0` | killed | trimmed_median_even (AssertionError) | — |
| M08 | LCR | evaluate_rounds: combine metric verdicts | `passed = all(entry["passed"] for entry in checks.values())` → `passed = any(entry["passed"] for entry in checks.values())` | killed | p95_over_limit_fails (AssertionError) | — |
| M09 | ROR | evaluate_rounds: round-count guard | `if len(samples) != thresholds.rounds:` → `if len(samples) < thresholds.rounds:` | killed | round_count_rejected (AssertionError) | — |
| M10 | EQL | parse_locust_stats_csv: Aggregated row selector | `row.get("Name") == "Aggregated"` → `row.get("Name") != "Aggregated"` | killed | parse_locust_csv (AssertionError) | — |
| M11 | LCR | trimmed_median: trim both extremes (equivalent) | `trimmed = ordered[1:-1]` → `trimmed = ordered` | equivalent | — | 删除首尾各一个元素不改变中位数（奇数取中间项、偶数取中间两项均值），因此在任意输入长度下与原实现语义等价；保留原写法是为了显式对齐 TASK.md “去掉最高与最低取中间 3 轮中位数”的表述。 |

Operators: ROR = relational operator replacement, AOR = arithmetic operator replacement, CR = constant replacement, LCR = logical/conditional replacement, EQL = equality operator negation.

Reproduce: `cd harbor_ecom_perf && python -m grader.checks.mutation_check`
