"""取证脚本：加载并校验模板配置，跑 5 组虚构样例，打印验收证据。

用法（在仓库根目录执行）：
    python3 scripts/run_notice_samples.py

输出对应 docs/orders/2445.md 的验收标准 1~4 与「无金额计算」证据：
  ① 加载器校验结果（feature_code / 提示词一致 / 5 种类型齐全 / 字段约束）
  ② 每个 thing 字段与 action_text 的字数检查（≤20 / ≤6）
  ③ 事实字段与系统输入逐字比对
  ④ 活动变更样例的「推测原因」扫描（应为空）
  ⑤ 金额/费用扫描（应为空）
所有样例均为虚构数据。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.ops.notice.checker import (  # noqa: E402
    check_lengths,
    find_amount_patterns,
    find_reason_markers,
)
from app.ops.notice.composer import (  # noqa: E402
    compose_notice,
    compare_fact_fields,
)
from app.ops.notice.loader import load_and_validate  # noqa: E402
from app.ops.notice.samples import FIVE_SAMPLES  # noqa: E402


def _j(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)


def main() -> int:
    config, issues = load_and_validate()

    print("=" * 70)
    print("① 加载器校验（验收标准 1）")
    print(f"  feature_code = {config.feature_code}")
    print(f"  notice_types = {[t.notification_type for t in config.notice_types]}")
    if issues:
        print("  校验失败：")
        for i in issues:
            print(f"    - [{i.path}] {i.message}")
        return 1
    print(f"  校验通过（0 个问题）")

    print()
    print("=" * 70)
    for idx, sample in enumerate(FIVE_SAMPLES, 1):
        notice = compose_notice(config, sample.template_key, sample.facts, sample.model_fields)
        report = check_lengths(notice, config)
        fact_cmp = compare_fact_fields(notice, sample.facts)

        print(f"样例 {idx}/5 · {notice.label}（{notice.notification_type}）")
        print("  组装结果（L2 草稿）：")
        payload = {
            "template_key": notice.template_key,
            "notification_type": notice.notification_type,
            "channels": list(notice.channels),
            "subscription_template_id": notice.subscription_template_id,
            "subscription_fields": [
                {
                    "key": f.key,
                    "label": f.label,
                    "type": f.type,
                    "source": f.source,
                    "value": f.value,
                }
                for f in notice.subscription_fields
            ],
            "in_site": {
                "title": notice.title,
                "body": notice.body,
                "action_text": notice.action_text,
            },
            "status": notice.status,
        }
        print(_j(payload))

        print("  ② 字数检查（thing ≤20 / action_text ≤6，见 max_len）：")
        for c in report.checks:
            flag = "OK " if c.ok else "OVER"
            where = f"{c.kind}.{c.key}({c.label})"
            if c.field_type:
                where += f"[{c.field_type}]"
            print(f"    [{flag}] {where}: {c.length} 字 / 上限 {c.max_len}")

        print("  ③ 事实字段逐字比对：")
        for fc in fact_cmp:
            ok = "一致" if fc.matches else "不一致"
            print(f"    [{ok}] {fc.key}: 输入={fc.input_value!r} 输出={fc.output_value!r}")

        # ④ 活动变更：不得出现输入里没有的推测原因
        if notice.notification_type == "event_change":
            markers = find_reason_markers(notice.body)
            print(f"  ④ 推测原因扫描（应为空）：{markers or '无'}")

        # ⑤ 金额红线
        amounts = find_amount_patterns(notice.title + notice.body + notice.action_text)
        print(f"  ⑤ 金额/费用扫描（应为空）：{amounts or '无'}")
        print("-" * 70)

    # 汇总断言（脚本作为 CI 证据用：任何一条不过就以非 0 退出）
    all_ok = True
    for sample in FIVE_SAMPLES:
        notice = compose_notice(config, sample.template_key, sample.facts, sample.model_fields)
        report = check_lengths(notice, config)
        if not report.ok:
            all_ok = False
        if not all(fc.matches for fc in compare_fact_fields(notice, sample.facts)):
            all_ok = False
        if notice.notification_type == "event_change" and find_reason_markers(notice.body):
            all_ok = False
        if find_amount_patterns(notice.title + notice.body + notice.action_text):
            all_ok = False

    print("=" * 70)
    print("汇总：", "全部通过 ✅" if all_ok else "存在失败 ❌")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
