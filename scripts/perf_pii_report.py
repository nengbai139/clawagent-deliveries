#!/usr/bin/env python3
"""个人信息扫描的**正反例报告**（订单 2961 · S4-PERF-001 · 验收 5.3）。

用法：

```bash
python3 scripts/perf_pii_report.py
```

输出三段：

1. **正例**：真实格式（邮箱/手机号/身份证/银行卡/人名/企业名/自由文本）⇒ 必须命中；
2. **反例**：虚构替身（`example.test` 邮箱 / `+86-000-TEST-` 电话 /
   `TESTID-` 证件 / `虚构人` 姓名 / 带 `（虚构）` 标记的自由文本）⇒ 不得误报；
3. **口径说明**：扫描范围（全量、不抽样、只认替身文法）。
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.perf.pii import NEGATIVE_SAMPLES, POSITIVE_SAMPLES, PiiScanner  # noqa: E402


def main() -> int:
    scanner = PiiScanner()

    print("=== ① 正例（真实格式 ⇒ 必须命中）===")
    positive_failed = 0
    for table, column, value in POSITIVE_SAMPLES:
        hits = scanner.scan_value(value, table=table, column=column)
        rules = ",".join(h.rule for h in hits) or "-"
        status = "HIT" if hits else "MISS"
        if not hits:
            positive_failed += 1
        print(f"[{status:4}] {table}.{column} = {value!r} ⇒ {rules}")
    print(f"正例未命中数：{positive_failed}（必须为 0）")

    print()
    print("=== ② 反例（虚构替身 ⇒ 不得误报）===")
    negative_failed = 0
    for table, column, value in NEGATIVE_SAMPLES:
        hits = scanner.scan_value(value, table=table, column=column)
        rules = ",".join(h.rule for h in hits) or "-"
        status = "CLEAN" if not hits else "FALSE-POSITIVE"
        if hits:
            negative_failed += 1
        print(f"[{status:13}] {table}.{column} = {value!r} ⇒ {rules}")
    print(f"反例误报数：{negative_failed}（必须为 0）")

    print()
    print("=== ③ 扫描口径 ===")
    print("· 全量扫描：八张表的「身份列 + 自由文本列」逐行扫，不抽样；")
    print("· 其余列的取值来自画像里的**封闭词表**（测试 "
          "test_non_scanned_columns_come_from_closed_vocabularies 钉住）；")
    print("· 只认约定的替身文法，其余一律算命中（不靠白名单放过）；")
    print("· 归一化：NFKC（全角→半角）、去空白、去分隔符后再匹配。")
    return 0 if (positive_failed == 0 and negative_failed == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())
