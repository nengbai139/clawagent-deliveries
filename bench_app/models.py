"""实验台的表模型（订单 #2982）。

⚠️ **只用于压测**：表名统一 `lab_` 前缀，与业务表物理隔离；数据由
`scripts/seed_lab.py` 用**固定随机种子**生成 ⇒ **全是虚构数据**，不含任何
真实个人信息或企业信息。

⚠️ **字段沿用客户统一技术约定**：业务表统一含
`id(UUID)`、`org_id`、`site_id`、`created_at`、`created_by`、`updated_at`、
`deleted_at`（软删除）；金额以「分」存整数。
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Index, Integer, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """实验台自己的声明式基类（**不并入 app.core.db.Base** ⇒ 不污染业务元数据）。"""


def _now() -> datetime:
    return datetime.now(timezone.utc)


class LabTenant(Base):
    """虚构会员企业（100 家，对应「约 100 家会员企业」的规模假设）。"""

    __tablename__ = "lab_tenants"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False)
    site_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )
    created_by: Mapped[str] = mapped_column(String(36), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    __table_args__ = (Index("ix_lab_tenants_org_id", "org_id"),)


class LabRecord(Base):
    """虚构业务记录（工作台列表/详情场景的读，写场景的落库对象）。"""

    __tablename__ = "lab_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False)
    site_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    tenant_id: Mapped[str] = mapped_column(String(36), nullable=False)
    title: Mapped[str] = mapped_column(String(128), nullable=False)
    amount_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    seq: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )
    created_by: Mapped[str] = mapped_column(String(36), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    __table_args__ = (
        Index("ix_lab_records_org_id", "org_id"),
        Index("ix_lab_records_tenant_id", "tenant_id"),
        Index("ix_lab_records_status", "status"),
    )


def deterministic_uuid(seed: int, kind: str, index: int) -> str:
    """由种子生成**可复现**的 UUID（uuid5）⇒ 同一 seed ⇒ 同一批 id。"""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"lab-{seed}-{kind}-{index}"))
