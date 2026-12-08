"""CRM 对象的状态 / 阶段枚举与**概览接口的响应块名**。

⚠️ **为什么枚举放这里而不是散落在聚合函数里**：
  ① 「开放 / active / 未结清」这类**状态集合是口径**（口径一变，八个块的数值
  全变）⇒ ⇒ 集中在**一个模块**里，改口径只改一处；
  ② 接口层可以按环境变量覆盖（真实 CRM 的状态枚举要跟业务确认后再冻结）
  ⇒ ⇒ 覆盖入口在 app/core/config.py，默认值见本模块。
"""

from __future__ import annotations

# ── 响应里的 8 个块（顺序 = 响应里的顺序）──────────────────────────────
SECTION_COMPANY = "company"
SECTION_CONTACTS = "contacts"
SECTION_MEMBERSHIP = "membership"
SECTION_INTERACTIONS = "interactions"
SECTION_LEADS = "leads"
SECTION_OPPORTUNITIES = "opportunities"
SECTION_CONTRACTS = "contracts"
SECTION_PAYMENTS = "payments"

#: 8 个块的固定顺序（company 在最前，payments 在最后）
SECTION_ORDER: tuple[str, ...] = (
    SECTION_COMPANY,
    SECTION_CONTACTS,
    SECTION_MEMBERSHIP,
    SECTION_INTERACTIONS,
    SECTION_LEADS,
    SECTION_OPPORTUNITIES,
    SECTION_CONTRACTS,
    SECTION_PAYMENTS,
)

# ── 状态 / 阶段取值（默认值，可由环境变量覆盖）─────────────────────────
LEAD_OPEN_STATUSES: tuple[str, ...] = ("open",)
OPPORTUNITY_OPEN_STAGES: tuple[str, ...] = ("open", "negotiating")
OPPORTUNITY_WON_STAGE = "won"
CONTRACT_ACTIVE_STATUSES: tuple[str, ...] = ("active",)
MEMBERSHIP_ACTIVE_STATUS = "active"
PAYMENT_UNPAID_STATUSES: tuple[str, ...] = ("unpaid",)

# ── 会籍层级（示例枚举）────────────────────────────────────────────────
MEMBERSHIP_TIERS: tuple[str, ...] = ("basic", "standard", "premium", "flagship")
