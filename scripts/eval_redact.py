#!/usr/bin/env python3
"""脱敏工具库评测：在 samples/redact_samples.csv 上计算召回率与误报率。

口径（与投标方案一致）：
- 召回率 = 标称命中且被正确替换为该类型的条数 ÷ 标称该类型的样本数；
- 误报率 = 错误替换的占位符总数 ÷ 全量样本数。

输出 5 项指标到 stdout（电话 / 身份证 / 姓名 / 地址召回率 + 误报率）。
"""

from __future__ import annotations

import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.security.anonymizer import redact  # noqa: E402

# 占位符类型 → 标称 label 名
_TYPE_MAP = {
    "电话": "phone",
    "身份证": "id_card",
    "银行卡": "bank_card",
    "姓名": "name",
    "地址": "address",
}


def _detected_types(text: str) -> list[str]:
    _, mapping = redact(text)
    out = []
    for placeholder in mapping:
        kind = placeholder.strip("〔〕").split("_")[0]
        if kind in _TYPE_MAP:
            out.append(_TYPE_MAP[kind])
    return out


def main() -> int:
    csv_path = ROOT / "samples" / "redact_samples.csv"
    rows = []
    with open(csv_path, "r", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            rows.append((row["text"], row["label"]))

    label_count: Counter = Counter()
    hit_count: Counter = Counter()
    wrong_replacements = 0

    for text, label in rows:
        expected = set(label.split(",")) if label != "none" else set()
        detected = _detected_types(text)
        detected_set = set(detected)
        for t in expected:
            label_count[t] += 1
            if t in detected_set:
                hit_count[t] += 1
        # 误报：检测到但标称没有的类型（多一个占位符算一次错误替换）
        wrong_replacements += sum(1 for t in detected if t not in expected)
        # 同一个类型检测到多个但标称只有一个：额外的也算误报
        for t in detected_set:
            extra = detected.count(t) - (1 if t in expected else 0)
            if extra > 0:
                wrong_replacements += extra

    total = len(rows)
    print(f"样本总数：{total}")
    for t in ("phone", "id_card", "name", "address"):
        recall = hit_count[t] / label_count[t] if label_count[t] else 0.0
        print(f"{t} 召回率：{recall:.2%}（{hit_count[t]}/{label_count[t]}）")
    fp_rate = wrong_replacements / total if total else 0.0
    print(f"误报率：{fp_rate:.2%}（错误替换 {wrong_replacements} 处 / 全量 {total} 条）")

    # 非零退出码：召回率没达标（供 CI / 一键验证）
    ok = (
        hit_count["phone"] == label_count["phone"]
        and hit_count["id_card"] == label_count["id_card"]
        and hit_count["name"] / label_count["name"] >= 0.95
        and hit_count["address"] / label_count["address"] >= 0.95
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
