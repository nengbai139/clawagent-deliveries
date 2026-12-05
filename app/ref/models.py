"""报备域的业务表。

统一约定（客户统一技术约定）：业务表含 id(UUID)、org_id、site_id、created_at、
created_by、updated_at、deleted_at（软删除）；金额一律以「分」存整数（本单无金额字段）。

三张表：
- `ref_reporters`  ：报备方（**渠道方账号与转介绍人共用同一种账号**，用
                     `reporter_type` 区分）；`iam_subject` 是统一身份模块（S2-IAM）
                     里的主体标识。
- `ref_reports`    ：一条报备（客户企业名 + 联系人 + 意向产品 + 状态机）。
- `ref_report_events`：报备的状态时间线（提交 / 受理 / 撤回 / 转化 / 奖励）。
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base

# ---------------------------------------------------------------------------
# 取值常量（接口层与业务层共用）
# ---------------------------------------------------------------------------

# 报备状态机：submitted → accepted → converted；submitted/accepted 可撤回 → withdrawn；
# 归属判定不通过 → rejected。
REPORT_STATUS_SUBMITTED = "submitted"
REPORT_STATUS_ACCEPTED = "accepted"
REPORT_STATUS_REJECTED = "rejected"
REPORT_STATUS_CONVERTED = "converted"
REPORT_STATUS_WITHDRAWN = "withdrawn"

REPORT_STATUSES = (
    REPORT_STATUS_SUBMITTED,
    REPORT_STATUS_ACCEPTED,
    REPORT_STATUS_REJECTED,
    REPORT_STATUS_CONVERTED,
    REPORT_STATUS_WITHDRAWN,
)

# 奖励状态（由结算侧回写，本单只读 + 时间线展示）
REWARD_STATUS_NONE = "none"
REWARD_STATUS_PENDING = "pending"
REWARD_STATUS_GRANTED = "granted"

# 报备方类型：渠道方账号 / 转介绍人（共用同一种账号）
REPORTER_TYPE_CHANNEL = "channel"
REPORTER_TYPE_INTRODUCER = "introducer"
REPORTER_TYPES = (REPORTER_TYPE_CHANNEL, REPORTER_TYPE_INTRODUCER)

# 时间线事件类型
EVENT_SUBMITTED = "submitted"
EVENT_ACCEPTED = "accepted"
EVENT_REJECTED = "rejected"
EVENT_WITHDRAWN = "withdrawn"
EVENT_UPDATED = "updated"
EVENT_CONVERTED = "converted"
EVENT_REWARD_CHANGED = "reward_changed"
EVENT_PROTECTION_PERIOD_ENDED = "protection_period_ended"

EVENT_LABELS = {
    EVENT_SUBMITTED: "提交",
    EVENT_ACCEPTED: "受理",
    EVENT_REJECTED: "归属判定未通过",
    EVENT_WITHDRAWN: "撤回",
    EVENT_UPDATED: "修改客户信息",
    EVENT_CONVERTED: "转化",
    EVENT_REWARD_CHANGED: "奖励状态变更",
    EVENT_PROTECTION_PERIOD_ENDED: "保护期截止",
}


def new_uuid() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class RefReporter(Base):
    """报备方（渠道方账号 / 转介绍人共用）。"""

    __tablename__ = "ref_reporters"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), index=True)
    site_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    # 统一身份模块（S2-IAM）里的主体标识 ⇒ 与 IAM 一一对应
    iam_subject: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    reporter_type: Mapped[str] = mapped_column(
        String(16), default=REPORTER_TYPE_CHANNEL, index=True
    )
    display_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 报备方**已同意**的规则版本（与平台当前版本不一致 ⇒ 需要重新同意）
    agreed_rules_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )

    reports: Mapped[list["RefReport"]] = relationship(back_populates="reporter")


class RefReport(Base):
    """一条报备。"""

    __tablename__ = "ref_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), index=True)
    site_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    reporter_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("ref_reporters.id"), index=True
    )
    # 客户信息
    customer_name: Mapped[str] = mapped_column(String(128))
    customer_uscc: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # 客户标识：归属判定与「客户标识释放」都按它来（统一社会信用代码优先，否则企业名）
    customer_key: Mapped[str] = mapped_column(String(128), index=True)
    # 联系人
    contact_name: Mapped[str] = mapped_column(String(64))
    contact_mobile: Mapped[str] = mapped_column(String(32))
    # 意向产品 & 备注
    intended_product: Mapped[str] = mapped_column(String(64))
    remark: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 状态机
    status: Mapped[str] = mapped_column(
        String(16), default=REPORT_STATUS_SUBMITTED, index=True
    )
    reason_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 提交时生效的规则版本
    rules_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # 保护期截止时间（受理成功才有）
    protection_period_end_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    converted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    reward_status: Mapped[str] = mapped_column(
        String(16), default=REWARD_STATUS_NONE
    )
    withdrawn_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # 报备时间（重新提交 ⇒ 新的报备时间；限流按它算）
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )

    reporter: Mapped[RefReporter] = relationship(back_populates="reports")


class RefReportEvent(Base):
    """报备状态时间线的一条事件。"""

    __tablename__ = "ref_report_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), index=True)
    site_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    report_id: Mapped[str] = mapped_column(String(36), index=True)
    event_type: Mapped[str] = mapped_column(String(32), index=True)
    from_status: Mapped[str | None] = mapped_column(String(16), nullable=True)
    to_status: Mapped[str | None] = mapped_column(String(16), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )
