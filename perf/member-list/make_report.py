"""订单 2963 · 生成压测汇总报告（member-list-report.md）。

表格列 = 请求类型、样本数、P95(ms)、错误数、错误率、阈值、结论；
附运行命令、结果文件校验值（sha256）与环境标识（mock / test_env）。

用法::

    python3 perf/member-list/make_report.py \
        --summary perf/member-list/results/member-list-summary.json \
        --jsonl perf/member-list/results/member-list-metrics.jsonl \
        --out perf/member-list/results/member-list-report.md \
        --command "k6 run --out json=... member-space-members.k6.js"
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List

REQUEST_TYPES = [
    "default_list",
    "filter_industry_lifecycle",
    "search_enterprise_name",
    "search_contact_name",
]


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description="生成会员列表压测汇总报告")
    parser.add_argument("--summary", required=True)
    parser.add_argument("--jsonl", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--command", default="")
    args = parser.parse_args()

    summary_path = Path(args.summary)
    jsonl_path = Path(args.jsonl)
    out_path = Path(args.out)

    summary: Dict[str, Any] = json.loads(summary_path.read_text(encoding="utf-8"))
    by_type = {g["request_type"]: g for g in summary.get("request_types", [])}

    rows: List[str] = []
    overall = summary.get("overall", {})

    def verdict(p95, rate, samples):
        if not samples:
            return "FAIL（无样本）"
        ok = p95 is not None and rate is not None and p95 < 1000 and rate < 0.005
        return "PASS" if ok else "FAIL"

    rows.append(
        "| 请求类型 | 样本数 | P95(ms) | 错误数 | 错误率 | 阈值 | 结论 |"
    )
    rows.append("|---|---|---|---|---|---|---|")
    rows.append(
        "| 总体 | %s | %s | %s | %s | p(95)<1000ms 且 rate<0.005 | %s |"
        % (
            overall.get("samples"),
            overall.get("p95_ms"),
            overall.get("error_count"),
            overall.get("error_rate"),
            verdict(overall.get("p95_ms"), overall.get("error_rate"), overall.get("samples")),
        )
    )
    for request_type in REQUEST_TYPES:
        g = by_type.get(request_type, {})
        rows.append(
            "| %s | %s | %s | %s | %s | p(95)<1000ms 且 rate<0.005 | %s |"
            % (
                request_type,
                g.get("samples"),
                g.get("p95_ms"),
                g.get("error_count"),
                g.get("error_rate"),
                verdict(g.get("p95_ms"), g.get("error_rate"), g.get("samples")),
            )
        )

    thresholds_lines = []
    for t in summary.get("thresholds", []):
        thresholds_lines.append(
            "| %s | `%s` | %s |" % (t.get("metric"), t.get("expression"), "pass" if t.get("ok") else "fail")
        )

    digests = []
    for p in (summary_path, jsonl_path):
        digests.append("| `%s` | `%s` |" % (p.as_posix(), sha256_of(p)))

    mode = summary.get("mode")
    mode_label = (
        "test_env（测试环境服务；本单在本地部署同契约服务执行，详见 docs/orders/2963.md）"
        if mode == "test_env"
        else "mock（接口桩，仅供脚本自测，不作为正式结果）"
    )

    text = """# 会员列表压测汇总报告（订单 2963）

| 项 | 值 |
|---|---|
| 任务 | 【S4-PERF-002】会员空间平台 · k6 压测脚本：会员列表、筛选与搜索 |
| run_id | `{run_id}` |
| 环境标识 | {mode_label} |
| 目标 | `{target}` |
| 开始时间(UTC) | `{started_at_utc}` |
| 结束时间(UTC) | `{finished_at_utc}` |
| k6 版本 | `{k6_version}` |
| 代码版本 | `{code_version}` |
| 种子版本 | `{seed_version}` |
| 负载阶段 | `{stage_plan}` |
| 页大小 / 最大页码 | {page_size} / {max_page} |
| 退出码 | `{exit_code}` |
| 总体结论 | **{verdict}** |

## 1. 分组统计

{rows}

> 口径：P95 取 k6 `http_req_duration` 的 `p(95)`（总体及四类标签分别统计）；
> 错误率取 `http_req_failed` 的 rate（失败请求数 ÷ 总请求数），预期状态固定为 200；
> P95 严格 `<1000ms`、错误率严格 `<0.5%`，等于阈值即失败。

## 2. 阈值判定

| 指标 | 阈值 | 结论 |
|---|---|---|
{thresholds}

## 3. 运行命令

```bash
{command}
```

## 4. 结果文件校验值（sha256）

| 文件 | sha256 |
|---|---|
{digests}

> 报告自身的 sha256 见运行记录（报告写在最后，无法自包含摘要）。

## 5. 说明

* 本报告由 `perf/member-list/make_report.py` 从 `member-list-summary.json` 与
  `member-list-metrics.jsonl` 生成，可用
  `python3 scripts/verify_member_list_results.py --results perf/member-list/results` 复核。
* 全部数据为虚构测试数据，不含任何真实企业或联系人信息。
""".format(
        run_id=summary.get("run_id"),
        mode_label=mode_label,
        target=summary.get("target"),
        started_at_utc=summary.get("started_at_utc"),
        finished_at_utc=summary.get("finished_at_utc"),
        k6_version=summary.get("k6_version"),
        code_version=summary.get("code_version"),
        seed_version=summary.get("seed_version"),
        stage_plan=summary.get("stage_plan"),
        page_size=summary.get("page_size"),
        max_page=summary.get("max_page"),
        exit_code=summary.get("exit_code"),
        verdict="pass" if summary.get("pass") else "fail",
        rows="\n".join(rows),
        thresholds="\n".join(thresholds_lines),
        command=args.command,
        digests="\n".join(digests),
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(text, encoding="utf-8")
    print("已生成报告：%s" % out_path)


if __name__ == "__main__":
    main()
