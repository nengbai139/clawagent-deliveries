#!/usr/bin/env python3
"""把 `ops/monitoring/metric_catalog.json` 渲染成运维手册里的**指标清单表**。

为什么要脚本渲染：
指标清单是「文档 + 看板 + 代码」三者的**唯一事实来源** ⇒ 如果表格手写，
迟早和看板对不上 ⇒ 由本脚本从 catalog 渲染，测试校验文档与 catalog 一致。

用法：
    python3 scripts/render_metric_catalog.py          # 写入 docs/ops/runbook-monitoring.md
    python3 scripts/render_metric_catalog.py --check  # 只校验文档是否与 catalog 一致（CI 用）
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
CATALOG_PATH = REPO_ROOT / "ops" / "monitoring" / "metric_catalog.json"
DOC_PATH = REPO_ROOT / "docs" / "ops" / "runbook-monitoring.md"

BEGIN_MARKER = "<!-- BEGIN CATALOG TABLE -->"
END_MARKER = "<!-- END CATALOG TABLE -->"

LAYER_ORDER = ["infra", "middleware", "app", "business"]


def render_table(catalog: dict) -> str:
    layer_names = {layer["key"]: layer["name"] for layer in catalog["layers"]}
    by_layer: dict[str, list[dict]] = {key: [] for key in LAYER_ORDER}
    for metric in catalog["metrics"]:
        by_layer.setdefault(metric["layer"], []).append(metric)

    lines: list[str] = []
    for layer_key in LAYER_ORDER:
        metrics = by_layer.get(layer_key, [])
        if not metrics:
            continue
        lines.append(f"### {layer_names[layer_key]}")
        lines.append("")
        lines.append("| 指标 | 含义 | 采集方式 | 单位 | 正常范围 |")
        lines.append("|---|---|---|---|---|")
        for metric in metrics:
            lines.append(
                "| `{metric}` | {meaning} | {collection} | {unit} | {normal} |".format(
                    metric=metric["metric"],
                    meaning=metric["meaning"],
                    collection=metric["collection"],
                    unit=metric["unit"],
                    normal=metric["normal_range"],
                )
            )
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="渲染指标清单表")
    parser.add_argument("--check", action="store_true", help="只校验不写盘")
    args = parser.parse_args(argv)

    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    table = render_table(catalog)

    if not DOC_PATH.exists():
        print(f"找不到 {DOC_PATH}", file=sys.stderr)
        return 1
    doc = DOC_PATH.read_text(encoding="utf-8")
    if BEGIN_MARKER not in doc or END_MARKER not in doc:
        print("文档里缺少 CATALOG TABLE 标记", file=sys.stderr)
        return 1

    head, rest = doc.split(BEGIN_MARKER, 1)
    _, tail = rest.split(END_MARKER, 1)
    new_doc = f"{head}{BEGIN_MARKER}\n\n{table}\n{END_MARKER}{tail}"

    if args.check:
        if new_doc != doc:
            print("docs/ops/runbook-monitoring.md 的指标清单表与 metric_catalog.json 不一致")
            return 1
        print("指标清单表与 ops/monitoring/metric_catalog.json 一致")
        return 0

    DOC_PATH.write_text(new_doc, encoding="utf-8")
    print(f"已更新 {DOC_PATH.relative_to(REPO_ROOT)} 的指标清单表")
    return 0


if __name__ == "__main__":
    sys.exit(main())
