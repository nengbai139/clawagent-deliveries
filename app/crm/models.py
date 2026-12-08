"""CRM 核心对象的业务表（企业 360 概览要聚合的 8 类对象）。

统一约定（客户技术约定）：
  - 每张业务表含 id(UUID 字符串)、org_id、site_id、created_at、created_by、
    updated_at、deleted_at（**软删除**：NULL = 未删除）；
  - 金额一律以「分」存**整数**（*_fen），不做浮点；
  - 状态用**字符串枚举**（取值集合见 app/crm/enums.py，接口层可由环境变量覆盖）。

⚠️ **为什么 8 类对象各一张表而不是一张宽表**：这 8 类对象的生命周期、权限
   粒度、状态机都不同（会籍有起止日期、合同有到期日、付款有期次）⇒ ⇒ 拆表
   ⇒ 聚合查询可以各自下推 **site_id / org_id / deleted_at / 状态** 过滤条件。
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


def new_uuid() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Company(Base):
    """会员企业（CRM 的根对象）。"""

    __tablename__ = "crm_companies"
    __table_args__ = (
        Index("ix_crm_companies_org_id", "org_id"),
        Index("ix_crm_companies_site_id", "site_id"),
        Index("ix_crm_companies_lifecycle_status", "lifecycle_status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False)
    site_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    lifecycle_status: Mapped[str] = mapped_column(String(32), nullable=False)
    # 健康分：0-100 的整数；health_score_at 是它被算出来的时间
    health_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    health_score_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )


class Contact(Base):
    """企业联系人（主联系人由 is_primary 标记）。"""

    __tablename__ = "crm_contacts"
    __table_args__ = (
        Index("ix_crm_contacts_org_id", "org_id"),
        Index("ix_crm_contacts_site_id", "site_id"),
        Index("ix_crm_contacts_company_id", "company_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False)
    site_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    company_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("crm_companies.id"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str | None] = mapped_column(String(64), nullable=True)
    mobile: Mapped[str | None] = mapped_column(String(32), nullable=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )


class Membership(Base):
    """会籍（当前有效 + 历史）。"""

    __tablename__ = "crm_memberships"
    __table_args__ = (
        Index("ix_crm_memberships_org_id", "org_id"),
        Index("ix_crm_memberships_site_id", "site_id"),
        Index("ix_crm_memberships_company_id", "company_id"),
        Index("ix_crm_memberships_status", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False)
    site_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    company_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("crm_companies.id"), nullable=False
    )
    tier: Mapped[str] = mapped_column(String(32), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )


class Interaction(Base):
    """互动记录（拜访 / 会议 / 跟进…）。"""

    __tablename__ = "crm_interactions"
    __table_args__ = (
        Index("ix_crm_interactions_org_id", "org_id"),
        Index("ix_crm_interactions_site_id", "site_id"),
        Index("ix_crm_interactions_company_id", "company_id"),
        Index("ix_crm_interactions_occurred_at", "occurred_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False)
    site_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    company_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("crm_companies.id"), nullable=False
    )
    type: Mapped[str] = mapped_column(String(32), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )


class Lead(Base):
    """线索。"""

    __tablename__ = "crm_leads"
    __table_args__ = (
        Index("ix_crm_leads_org_id", "org_id"),
        Index("ix_crm_leads_site_id", "site_id"),
        Index("ix_crm_leads_company_id", "company_id"),
        Index("ix_crm_leads_status", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False)
    site_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    company_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("crm_companies.id"), nullable=False
    )
    title: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    amount_fen: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )


class Opportunity(Base):
    """商机（阶段用 stage 表达；金额为预计首年金额，单位分）。"""

    __tablename__ = "crm_opportunities"
    __table_args__ = (
        Index("ix_crm_opportunities_org_id", "org_id"),
        Index("ix_crm_opportunities_site_id", "site_id"),
        Index("ix_crm_opportunities_company_id", "company_id"),
        Index("ix_crm_opportunities_stage", "stage"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False)
    site_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    company_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("crm_companies.id"), nullable=False
    )
    name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    stage: Mapped[str] = mapped_column(String(16), nullable=False)
    expected_first_year_amount_fen: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )
    closed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )


class Contract(Base):
    """合同（金额单位分，end_date 是到期日）。"""

    __tablename__ = "crm_contracts"
    __table_args__ = (
        Index("ix_crm_contracts_org_id", "org_id"),
        Index("ix_crm_contracts_site_id", "site_id"),
        Index("ix_crm_contracts_company_id", "company_id"),
        Index("ix_crm_contracts_status", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False)
    site_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    company_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("crm_companies.id"), nullable=False
    )
    contract_no: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    amount_fen: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )


class Payment(Base):
    """付款期次（未结清 / 已结清；金额单位分）。"""

    __tablename__ = "crm_payments"
    __table_args__ = (
        Index("ix_crm_payments_org_id", "org_id"),
        Index("ix_crm_payments_site_id", "site_id"),
        Index("ix_crm_payments_company_id", "company_id"),
        Index("ix_crm_payments_status", "status"),
        Index("ix_crm_payments_due_date", "due_date"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False)
    site_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    company_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("crm_companies.id"), nullable=False
    )
    period_no: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    amount_fen: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    paid_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )
