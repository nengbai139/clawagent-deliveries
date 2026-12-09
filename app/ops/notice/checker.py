"""字段级字数约束检查器（验收标准 2）。

对「组装后的通知」做逐字段字数检查：
- 订阅消息每个字段：value 长度 ≤ 该字段 max_len（thing ≤ 20、phrase ≤ 5、
  character_string ≤ 32、time ≤ 24 —— 上限从 config 读，不写死）。
- 站内通知：title ≤ 30、body ≤ 200、action_text ≤ 6。

另含两类文案红线检查（供组装器与测试复用）：
- 金额/费用红线：不得出现费用计算（AI 不计算金额）。
- 活动变更红线：不得出现输入里没有的推测原因。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.ops.notice.loader import InSiteSpec, NoticeTemplateConfig


@dataclass(frozen=True)
class SubscriptionField:
    """组装后的订阅消息字段。"""

    key: str
    label: str
    type: str
    value: str
    source: str  # "fact" | "model"
    max_len: int


@dataclass(frozen=True)
class ComposedNotice:
    """一条组装完成的 L2 草稿（未持久化）。"""

    template_key: str
    notification_type: str
    label: str
    channels: tuple[str, ...]
    subscription_template_id: str
    subscription_fields: tuple[SubscriptionField, ...]
    title: str
    body: str
    action_text: str
    status: str = "draft"


@dataclass(frozen=True)
class LengthCheck:
    """单个字段的字数检查结果。"""

    kind: str  # "subscription" | "in_site"
    key: str
    label: str
    field_type: str | None
    value: str
    length: int
    max_len: int

    @property
    def ok(self) -> bool:
        return self.length <= self.max_len


@dataclass(frozen=True)
class CheckReport:
    checks: tuple[LengthCheck, ...]

    @property
    def ok(self) -> bool:
        return all(c.ok for c in self.checks)

    @property
    def violations(self) -> tuple[LengthCheck, ...]:
        return tuple(c for c in self.checks if not c.ok)


def check_lengths(notice: ComposedNotice, config: NoticeTemplateConfig) -> CheckReport:
    """逐字段检查字数（订阅消息字段 + 站内通知 title/body/action_text）。"""
    checks: list[LengthCheck] = []
    for f in notice.subscription_fields:
        checks.append(
            LengthCheck(
                kind="subscription",
                key=f.key,
                label=f.label,
                field_type=f.type,
                value=f.value,
                length=len(f.value),
                max_len=f.max_len,
            )
        )
    in_site: InSiteSpec = config.in_site
    checks.append(
        LengthCheck("in_site", "title", "站内标题", None, notice.title, len(notice.title), in_site.title)
    )
    checks.append(
        LengthCheck("in_site", "body", "站内正文", None, notice.body, len(notice.body), in_site.body)
    )
    checks.append(
        LengthCheck(
            "in_site", "action_text", "操作文案", None, notice.action_text,
            len(notice.action_text), in_site.action_text,
        )
    )
    return CheckReport(tuple(checks))


# ---- 金额 / 费用红线 -----------------------------------------------------
#
# 「不得出现费用计算，AI 不计算金额」：只拦「金额数字/货币符号」，不拦
# 「免费」「费用已含」这类不产生计算结果的表述。
_AMOUNT_PATTERNS = (
    re.compile(r"[¥￥]"),                       # 货币符号
    re.compile(r"\d+(?:\.\d+)?\s*[元块]"),      # 数字 + 元/块
    re.compile(r"金额"),                         # 直接出现“金额”
)


def find_amount_patterns(text: str) -> list[str]:
    """返回命中的金额/费用片段（空列表 == 无金额计算）。"""
    hits: list[str] = []
    for pat in _AMOUNT_PATTERNS:
        for m in pat.findall(text):
            hits.append(m)
    return hits


# ---- 活动变更红线 -------------------------------------------------------
#
# 「活动变更类必须如实说明变更项，变更内容由输入给出，不得推测原因」：
# 用一组「推测原因」标记词做守卫（提示词同样约束，这里做机器可复核的第二道闸）。
REASON_MARKERS = ("因为", "由于", "原因是", "推测", "可能", "也许", "估计", "据猜测")


def find_reason_markers(text: str) -> list[str]:
    """返回命中的推测原因标记（空列表 == 未推测原因）。"""
    return [m for m in REASON_MARKERS if m in text]
