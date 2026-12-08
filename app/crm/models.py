"""CRM 核心对象：互动（interaction）与联系人占位表。

统一约定：业务表含 id(UUID)、org_id、site_id、created_at、created_by、
updated_at、deleted_at（软删除）。

本单（#2844）只建两张表：

- `interactions`：互动时间线（企业 / 联系人详情页时间线与个人待办的唯一来源）；
- `contacts`：联系人**同构本地占位表**（正式 CRM 的联系人名称与「已合并」标记
  接入前占位，见 docs/orders/2844.md 的对接点）。

「排除软删除与已合并记录」在互动层面由两条规则实现：
`deleted_at IS NULL`（未软删）与 `merged_into_id IS NULL`（未被合并）。
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


def new_uuid() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Contact(Base):
    """联系人占位表（正式 CRM 接入前的同构占位）。"""

    __tablename__ = "contacts"
    __table_args__ = (Index("ix_contacts_org_id", "org_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False)
    site_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    # 已合并标记：指向合并后保留的那条联系人记录；非空即「已合并，应排除」。
    merged_into_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )


class Interaction(Base):
    """互动（时间线）记录。"""

    __tablename__ = "interactions"
    __table_args__ = (
        # 主分页索引：org_id + company_id + (occurred_at, id)。
        # 查询按 (occurred_at DESC, id DESC) 排序；PostgreSQL 对普通 btree
        # 支持反向扫描，故这里用升序列即可满足降序查询。
        Index(
            "ix_interactions_org_company_occurred_id",
            "org_id",
            "company_id",
            "occurred_at",
            "id",
        ),
        # 补齐 owner / contact / lead / opportunity 查询索引（统一带 org_id 前缀）。
        Index(
            "ix_interactions_org_contact_occurred_id",
            "org_id",
            "contact_id",
            "occurred_at",
            "id",
        ),
        Index(
            "ix_interactions_org_owner_occurred_id",
            "org_id",
            "owner_user_id",
            "occurred_at",
            "id",
        ),
        Index(
            "ix_interactions_org_lead_occurred_id",
            "org_id",
            "lead_id",
            "occurred_at",
            "id",
        ),
        Index(
            "ix_interactions_org_opportunity_occurred_id",
            "org_id",
            "opportunity_id",
            "occurred_at",
            "id",
        ),
        # 无对象 id、仅时间范围的查询走这个（org_id + occurred_at + id）。
        Index("ix_interactions_org_occurred_id", "org_id", "occurred_at", "id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False)
    site_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    company_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    contact_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    # 联系人名称冗余存一份（正式 CRM 未接入前由本地 contacts 占位表同步而来）。
    contact_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    type: Mapped[str] = mapped_column(String(32), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    duration_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    next_action: Mapped[str | None] = mapped_column(Text, nullable=True)
    next_action_due: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    owner_user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    lead_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    opportunity_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    source: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 已合并记录标记：指向合并后保留的那条互动；非空即「已合并，应排除」。
    merged_into_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )
