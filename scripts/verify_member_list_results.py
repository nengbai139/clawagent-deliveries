"""订单 2963 · 复核压测结果文件：按标签复算样本数 / P95 / 错误率，并与汇总、报告比对。

用法::

    python3 scripts/verify_member_list_results.py \
        --results perf/member-list/results

复核内容（对应订单 2963 的三条验收标准）：
1. 四类请求都有有效样本，且总体与四类分组的 P95 < 1000ms、错误率 < 0.5%；
2. 汇总里的 exit_code / pass 与阈值判定一致（不达标 ⇒ 非零退出码）；
3. 结果文件齐备（summary / jsonl / report）且校验值与报告记录一致。

退出码：0 = 全部通过；1 = 有复核不通过项。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from pathlib import Path
from typing import Any, Dict, List

REQUEST_TYPES = [
    "default_list",
    "filter_industry_lifecycle",
    "search_enterprise_name",
    "search_contact_name",
]

P95_LIMIT_MS = 1000.0
ERROR_RATE_LIMIT = 0.005


def percentile(sorted_values: List[float], q: float) -> float:
    """k6 的 p(q) 算法：排序后线性插值（与 numpy percentile 的 linear 一致）。

    对照：k6 对 1..100 的 Trend 给出 p(95)=95.05、med=50.5 ⇒ 线性插值口径。
    """
    if not sorted_values:
        return float("nan")
    if len(sorted_values) == 1:
        return sorted_values[0]
    pos = (len(sorted_values) - 1) * (q / 100.0)
    lower = math.floor(pos)
    upper = min(lower + 1, len(sorted_values) - 1)
    frac = pos - lower
    return sorted_values[lower] + frac * (sorted_values[upper] - sorted_values[lower])


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    return rows


def group_stats(rows: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    stats: Dict[str, Dict[str, Any]] = {}
    for request_type in REQUEST_TYPES:
        subset = [r for r in rows if r.get("request_type") == request_type]
        durations = sorted(float(r["duration_ms"]) for r in subset)
        errors = [r for r in subset if r.get("failed")]
        stats[request_type] = {
            "samples": len(subset),
            "p95_ms": percentile(durations, 95),
            "error_count": len(errors),
            "error_rate": (len(errors) / len(subset)) if subset else float("nan"),
            "pages": sorted({int(r["page"]) for r in subset if "page" in r}),
        }
    return stats


def main() -> int:
    parser = argparse.ArgumentParser(description="复核会员列表压测结果")
    parser.add_argument("--results", default="perf/member-list/results")
    args = parser.parse_args()

    results = Path(args.results)
    summary_path = results / "member-list-summary.json"
    jsonl_path = results / "member-list-metrics.jsonl"
    report_path = results / "member-list-report.md"

    failures: List[str] = []
    threshold_failures: List[str] = []
    notes: List[str] = []

    for p in (summary_path, jsonl_path, report_path):
        if not p.exists():
            failures.append("缺少结果文件：%s" % p)
    if failures:
        for f in failures:
            print("FAIL %s" % f)
        return 1

    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    rows = load_jsonl(jsonl_path)
    stats = group_stats(rows)

    print("== 复核 %s ==" % results)
    print("mode=%s  exit_code=%s  pass=%s" % (summary.get("mode"), summary.get("exit_code"), summary.get("pass")))

    # ---- 验收 1：四类请求 + 阈值 ----
    for request_type in REQUEST_TYPES:
        st = stats[request_type]
        if st["samples"] <= 0:
            failures.append("%s 没有有效样本" % request_type)
            threshold_failures.append("%s 没有有效样本" % request_type)
            print("FAIL %-32s samples=%d（无样本）" % (request_type, st["samples"]))
            continue
        ok_p95 = st["p95_ms"] < P95_LIMIT_MS
        ok_err = st["error_rate"] < ERROR_RATE_LIMIT
        if not ok_p95:
            failures.append("%s P95 %.3fms 未小于 %.0fms" % (request_type, st["p95_ms"], P95_LIMIT_MS))
            threshold_failures.append("%s P95 %.3fms 未小于 %.0fms" % (request_type, st["p95_ms"], P95_LIMIT_MS))
        if not ok_err:
            failures.append("%s 错误率 %.5f 未小于 %.3f" % (request_type, st["error_rate"], ERROR_RATE_LIMIT))
            threshold_failures.append("%s 错误率 %.5f 未小于 %.3f" % (request_type, st["error_rate"], ERROR_RATE_LIMIT))
        print(
            "%s %-32s samples=%-7d p95=%-9.3f error_rate=%.5f p95<1000:%s err<0.005:%s"
            % ("PASS" if (ok_p95 and ok_err) else "FAIL", request_type, st["samples"], st["p95_ms"], st["error_rate"], ok_p95, ok_err)
        )
        if request_type == "default_list":
            covered = [p for p in range(1, 21) if p in st["pages"]]
            print(
                "     default_list 覆盖页码 %s（1..20 全部覆盖：%s）"
                % (covered, len(covered) == 20)
            )
            if len(covered) != 20:
                failures.append("default_list 未覆盖第 1..20 页")

    # 阈值/样本层面的失败 ⇒ 决定 k6 应当以什么码退出
    gate_failures = list(threshold_failures)

    # ---- 汇总与复算结果一致性 ----
    by_type = {g["request_type"]: g for g in summary.get("request_types", [])}
    for request_type in REQUEST_TYPES:
        st = stats[request_type]
        g = by_type.get(request_type)
        if not g:
            failures.append("汇总里缺少 %s 的统计" % request_type)
            continue
        if g.get("samples") != st["samples"]:
            failures.append(
                "%s 样本数不一致：汇总 %s / 复算 %s" % (request_type, g.get("samples"), st["samples"])
            )
        p95_gap = abs(float(g.get("p95_ms", 0)) - st["p95_ms"])
        if p95_gap > max(1.0, 0.01 * st["p95_ms"]):
            failures.append(
                "%s P95 不一致：汇总 %s / 复算 %.3f" % (request_type, g.get("p95_ms"), st["p95_ms"])
            )
        if g.get("error_count") != st["error_count"]:
            failures.append(
                "%s 错误数不一致：汇总 %s / 复算 %s"
                % (request_type, g.get("error_count"), st["error_count"])
            )
        notes.append(
            "%s: 汇总 samples=%s p95=%s error_count=%s ↔ 复算 samples=%d p95=%.3f error_count=%d"
            % (request_type, g.get("samples"), g.get("p95_ms"), g.get("error_count"), st["samples"], st["p95_ms"], st["error_count"])
        )

    # ---- 验收 2：退出码与阈值判定一致 ----
    thresholds = summary.get("thresholds", [])
    failed_thresholds = [t for t in thresholds if not t.get("ok")]
    expected_exit = 0 if (not failed_thresholds and not gate_failures) else 99
    actual_exit = summary.get("exit_code")
    if actual_exit != expected_exit:
        failures.append(
            "汇总 exit_code=%s 与阈值判定不一致（期望 %s）" % (actual_exit, expected_exit)
        )
    if summary.get("pass") is not True:
        failures.append("汇总 pass 不是 true")
    print(
        "阈值判定：%d 项，越界 %d 项 ⇒ exit_code=%s（期望 %s）"
        % (len(thresholds), len(failed_thresholds), actual_exit, expected_exit)
    )

    # ---- 验收 3：结果文件与校验值 ----
    report_text = report_path.read_text(encoding="utf-8")
    for path in (summary_path, jsonl_path, report_path):
        digest = sha256_of(path)
        print("sha256 %-56s %s" % (path.as_posix(), digest))
        if path is not report_path:
            if digest not in report_text:
                failures.append("报告里没有记录 %s 的 sha256" % path.as_posix())

    for note in notes:
        print("INFO %s" % note)

    if failures:
        print("\n复核不通过：")
        for f in failures:
            print("  - %s" % f)
        return 1

    print("\n复核通过：四类请求样本齐全，P95 < %gms、错误率 < %g，与汇总一致，退出码一致。"
          % (P95_LIMIT_MS, ERROR_RATE_LIMIT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
