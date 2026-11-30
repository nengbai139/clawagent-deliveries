"""订单 2963 · 把 k6 原生 JSON 输出整理成逐请求的 JSONL（member-list-metrics.jsonl）。

输入：``k6 run -o json=<raw.jsonl>`` 产生的 k6 原生逐样本输出（每行一个 JSON）。
输出：每行一个请求记录，字段 = 时间、请求类型、方法、脱敏 URL、状态、耗时(ms)、
      错误、是否失败、VU、迭代、场景，外加分页/筛选/搜索的入参标签。

用法::

    python3 perf/member-list/collect_metrics.py \
        --raw /tmp/member-list-raw.jsonl \
        --out perf/member-list/results/member-list-metrics.jsonl
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Dict

KEEP_METRIC = "http_req_duration"
HOST_RE = re.compile(r"^(https?://)([^/?#]+)")

# 只统计 4 类受测请求；setup 阶段的探测请求单独计数
REQUEST_TYPES = {
    "default_list",
    "filter_industry_lifecycle",
    "search_enterprise_name",
    "search_contact_name",
}


def redact(url: str) -> str:
    """脱敏 URL：把 host（含端口、可能含账号口令）打码，路径与查询参数保留。"""
    if not url:
        return url
    return HOST_RE.sub(r"\1<redacted-host>", url)


def main() -> None:
    parser = argparse.ArgumentParser(description="k6 原生输出 → 逐请求 JSONL")
    parser.add_argument("--raw", required=True, help="k6 -o json= 产生的原始文件")
    parser.add_argument("--out", required=True, help="输出的 member-list-metrics.jsonl")
    args = parser.parse_args()

    raw_path = Path(args.raw)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    kept = 0
    setup_probes = 0
    other_points = 0
    with raw_path.open("r", encoding="utf-8") as fin, out_path.open("w", encoding="utf-8") as fout:
        for line in fin:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            if obj.get("type") != "Point" or obj.get("metric") != KEEP_METRIC:
                other_points += 1
                continue
            data = obj.get("data") or {}
            tags = data.get("tags") or {}
            request_type = tags.get("request_type", "")
            if request_type not in REQUEST_TYPES:
                setup_probes += 1
                continue

            expected = str(tags.get("expected_response", "true")).lower() == "true"
            record: Dict[str, Any] = {
                "time": data.get("time"),
                "request_type": request_type,
                "method": tags.get("method", "GET"),
                "url": redact(tags.get("url", "")),
                "status": int(tags.get("status", "0") or 0),
                "duration_ms": round(float(data.get("value", 0.0)), 3),
                "error": tags.get("error", "") or "",
                "failed": (not expected) or bool(tags.get("error")),
                "vu": int(tags.get("vu_id", "0") or 0),
                "iteration": int(tags.get("vu_iter", "0") or 0),
                "scenario": tags.get("scenario", ""),
            }
            for extra in ("page", "industry", "lifecycle_status", "search_field"):
                if extra in tags:
                    record[extra] = tags[extra]
            fout.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
            kept += 1

    print(
        "已整理逐请求记录：%d 条 → %s（跳过 setup 探测 %d 条、其它指标点 %d 条）"
        % (kept, out_path, setup_probes, other_points)
    )


if __name__ == "__main__":
    main()
