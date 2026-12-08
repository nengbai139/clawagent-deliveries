"""企业 360 概览的响应 schema（8 个块 + hidden_sections）。

⚠️ **两条规则**：
  ① **无权限的块 = null**（键保留、值为 null）⇒ ⇒ 字段类型是 `X | None`，
     **不是省略键**；
  ② **有权限但看不到金额** ⇒ ⇒ **金额字段整个不出现**（不是 null）。
     这两条只能用「块级 null」与「字段级省略」区分 ⇒ ⇒ 序列化时
     **块级保留 null、字段级省略**（见 app/crm/service.py 的投影逻辑）。
"""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class CompanySection(BaseModel):
    """企业基础字段 + 生命周期 + 健康分。"""

    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    lifecycle_status: str
    health_score: int | None = None
    health_score_at: datetime | None = None


class ContactsSection(BaseModel):
    """主联系人 + 联系人总数。"""

    model_config = ConfigDict(extra="forbid")

    primary_contact_id: str | None = None
    primary_contact_name: str | None = None
    primary_contact_title: str | None = None
    primary_contact_mobile_masked: str | None = None
    total_count: int = 0


class MembershipSection(BaseModel):
    """当前有效会籍 + 历史会籍条数。"""

    model_config = ConfigDict(extra="forbid")

    tier: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    status: str | None = None
    days_to_end: int | None = None
    history_count: int = 0


class InteractionItem(BaseModel):
    """一条互动的摘要。"""

    model_config = ConfigDict(extra="forbid")

    id: str
    type: str
    occurred_at: datetime
    summary_preview: str | None = None


class InteractionsSection(BaseModel):
    """最近 N 条互动 + 窗口期互动次数 + 距最近一次的天数。"""

    model_config = ConfigDict(extra="forbid")

    recent: list[InteractionItem] = Field(default_factory=list)
    window_count: int = 0
    days_since_last_interaction: int | None = None


class LeadsSection(BaseModel):
    """开放线索数。"""

    model_config = ConfigDict(extra="forbid")

    open_count: int = 0


class WonOpportunity(BaseModel):
    """最近赢的一条商机。"""

    model_config = ConfigDict(extra="forbid")

    id: str
    name: str | None = None
    stage: str
    expected_first_year_amount_fen: int | None = None
    closed_at: datetime | None = None


class OpportunitiesSection(BaseModel):
    """开放商机数 / 开放商机金额合计 / 最近赢单。"""

    model_config = ConfigDict(extra="forbid")

    open_count: int = 0
    open_expected_first_year_amount_fen: int | None = None
    latest_won: WonOpportunity | None = None


class NearestExpiringContract(BaseModel):
    """最近到期的一份合同。"""

    model_config = ConfigDict(extra="forbid")

    contract_no: str
    end_date: date


class ContractsSection(BaseModel):
    """有效合同数 / 有效合同金额合计 / 最近到期合同。"""

    model_config = ConfigDict(extra="forbid")

    active_count: int = 0
    active_amount_fen: int | None = None
    nearest_expiring: NearestExpiringContract | None = None


class PaymentsSection(BaseModel):
    """未结清 / 逾期情况。"""

    model_config = ConfigDict(extra="forbid")

    unpaid_count: int = 0
    outstanding_total_fen: int | None = None
    overdue_count: int = 0
    earliest_overdue_due_date: date | None = None


class CompanyOverviewResponse(BaseModel):
    """GET /api/crm/companies/{id}/overview 的响应。"""

    model_config = ConfigDict(extra="forbid")

    company: CompanySection
    contacts: ContactsSection | None = None
    membership: MembershipSection | None = None
    interactions: InteractionsSection | None = None
    leads: LeadsSection | None = None
    opportunities: OpportunitiesSection | None = None
    contracts: ContractsSection | None = None
    payments: PaymentsSection | None = None
    hidden_sections: list[str] = Field(default_factory=list)
