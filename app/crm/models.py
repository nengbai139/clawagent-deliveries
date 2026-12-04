"""CRM 核心对象（会籍 / 企业）。

统一约定：业务表含 id(UUID)、org_id、site_id、created_at、created_by、updated_at、
deleted_at（软删除）；金额一律以「分」存整数。

⚠️ **关于「会籍模型」的归属**（2026-11-30，订单 #2889）：
   本仓库合并到 main 时尚**没有** CRM 核心对象表 ⇒ ⇒ 会籍与企业两张表由本单
   落盘（`crm_memberships` / `crm_companies`），字段按任务书「注册跟踪字段」
   一节对齐。⇒ ⇒ **「企业变更历史」工单合入后**，只需把 `app/crm/change_log.py`
   换成对方的 `crm_change_log` 表与 `record_change(...)`，本单的模型不必动
   （本单只依赖会籍的 10 个字段，不依赖变更历史表的结构细节）。

档位顺序（**升降级判定口径**）：flex < standard < premium < strategic。
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


def new_uuid() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# 档位（tier）与会籍状态（status）取值
# ---------------------------------------------------------------------------

TIER_FLEX = "flex"
TIER_STANDARD = "standard"
TIER_PREMIUM = "premium"
TIER_STRATEGIC = "strategic"

#: 档位顺序 ⇒ 升档 = 序号变大，降档 = 序号变小
TIER_ORDER: dict[str, int] = {
    TIER_FLEX: 0,
    TIER_STANDARD: 1,
    TIER_PREMIUM: 2,
    TIER_STRATEGIC: 3,
}

STATUS_ACTIVE = "active"
STATUS_SUSPENDED = "suspended"
STATUS_TERMINATED = "terminated"
STATUS_EXPIRED = "expired"
#: 被合并（合并到另一条会籍）⇒ 源会籍的行仍然保留，历史仍要出现在企业时间轴里
STATUS_MERGED = "merged"


class Company(Base):
    """会员企业。"""

    __tablename__ = "crm_companies"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), index=True)
    site_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    name: Mapped[str] = mapped_column(String(128))
    credit_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )


class Membership(Base):
    """会籍（一家企业在某个会员空间的会籍）。"""

    __tablename__ = "crm_memberships"
    __table_args__ = (
        # 企业时间轴按 (company_id, tier) 过滤与排序 ⇒ 走复合索引
        Index("ix_crm_memberships_company_tier", "company_id", "tier"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), index=True)
    site_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    company_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("crm_companies.id"), index=True
    )

    # ↓↓↓ 本单注册跟踪的 10 个字段 ↓↓↓
    tier: Mapped[str] = mapped_column(String(16), index=True)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default=STATUS_ACTIVE, index=True)
    seat_count: Mapped[int] = mapped_column(Integer, default=1)
    annual_fee_fen: Mapped[int] = mapped_column(BigInteger, default=0)
    contract_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    renewal_of_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("crm_memberships.id"), nullable=True, index=True
    )
    terminated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    terminate_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # ↑↑↑ 10 个跟踪字段 ↑↑↑

    #: 被合并时指向目标会籍（源会籍行保留 ⇒ 历史仍可追溯）
    merged_into_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("crm_memberships.id"), nullable=True, index=True
    )

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )

    @property
    def tier_rank(self) -> int | None:
        return TIER_ORDER.get(self.tier)
