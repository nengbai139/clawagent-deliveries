"""组装订阅消息与站内通知（L2 草稿）。

职责：
- 事实字段（source=fact）：从 facts 逐字取，**不经过任何改写**。
- 提示类/站内字段（source=model）：从 model_fields 取。
- 组装后立即做字数检查与金额红线检查（fail-closed）：超长或出现金额计算即抛异常，
  不会产出可进入复核队列的草稿。
"""

from __future__ import annotations

from dataclasses import dataclass

from app.ops.notice.checker import (
    ComposedNotice,
    SubscriptionField,
    check_lengths,
    find_amount_patterns,
)
from app.ops.notice.loader import NoticeTemplateConfig


class NoticeValidationError(ValueError):
    """组装结果不满足字段级约束时抛出。"""


def compose_notice(
    config: NoticeTemplateConfig,
    template_key: str,
    facts: dict[str, str],
    model_fields: dict[str, str],
) -> ComposedNotice:
    """组装一条通知草稿；不满足约束时抛 NoticeValidationError（fail-closed）。"""
    spec = config.by_template_key(template_key)

    fields: list[SubscriptionField] = []
    for f in spec.fields:
        if f.source == "fact":
            # 事实字段必须由系统输入给出，缺了就报错（不能拿模型编）
            if f.key not in facts:
                raise NoticeValidationError(
                    f"{template_key} 缺事实字段 facts[{f.key!r}]"
                )
            value = facts[f.key]
        else:
            if f.key not in model_fields:
                raise NoticeValidationError(
                    f"{template_key} 缺模型字段 model_fields[{f.key!r}]"
                )
            value = model_fields[f.key]
        fields.append(
            SubscriptionField(
                key=f.key,
                label=f.label,
                type=f.type,
                value=value,
                source=f.source,
                max_len=f.max_len,
            )
        )

    title = model_fields.get("title", "")
    body = model_fields.get("body", "")
    action_text = model_fields.get("action_text") or config.in_site.action_text_default

    notice = ComposedNotice(
        template_key=spec.template_key,
        notification_type=spec.notification_type,
        label=spec.label,
        channels=spec.channels,
        subscription_template_id=spec.subscription_template_id,
        subscription_fields=tuple(fields),
        title=title,
        body=body,
        action_text=action_text,
        status="draft",
    )

    report = check_lengths(notice, config)
    if not report.ok:
        details = "; ".join(
            f"{c.kind}.{c.key}({c.label})={c.length}字 > 上限{c.max_len}"
            for c in report.violations
        )
        raise NoticeValidationError(f"字数超限：{details}")

    for field_value in (notice.title, notice.body, notice.action_text):
        hits = find_amount_patterns(field_value)
        if hits:
            raise NoticeValidationError(
                f"出现费用/金额计算（AI 不得计算金额）：{hits}"
            )

    return notice


@dataclass(frozen=True)
class FactComparison:
    """单个事实字段的逐字比对结果。"""

    key: str
    input_value: str
    output_value: str

    @property
    def matches(self) -> bool:
        return self.input_value == self.output_value


def compare_fact_fields(
    notice: ComposedNotice, facts: dict[str, str]
) -> tuple[FactComparison, ...]:
    """验收标准 3：事实字段的输出值必须与系统输入逐字一致。"""
    out: list[FactComparison] = []
    for f in notice.subscription_fields:
        if f.source == "fact":
            out.append(
                FactComparison(key=f.key, input_value=facts[f.key], output_value=f.value)
            )
    return tuple(out)
