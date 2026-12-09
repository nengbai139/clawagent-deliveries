"""通知草稿（L2）持久化：产出进入 S5-GW 复核队列。

统一约定：业务表含 id(UUID)、org_id、site_id、created_at、created_by、
updated_at、deleted_at（软删除）。

状态机（本单只负责到 draft）：
    draft → submitted（进复核队列，S5-GW 对接点）→ approved（主管批准）
          → pushed（通知模块人工触发，**不在本单范围**）
本功能**不得直接对外发送**。
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


def new_uuid() -> str:
    import uuid

    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# 草稿状态取值
STATUS_DRAFT = "draft"
STATUS_SUBMITTED = "submitted"
STATUS_APPROVED = "approved"
STATUS_PUSHED = "pushed"  # 仅作状态定义，本单不写入


class NoticeDraft(Base):
    """订阅消息 / 站内通知的 L2 草稿（待复核，不直接推送）。"""

    __tablename__ = "notice_drafts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), index=True)
    site_id: Mapped[str | None] = mapped_column(String(36), nullable=True)

    feature_code: Mapped[str] = mapped_column(String(64), default="ops.copy.notice", index=True)
    template_key: Mapped[str] = mapped_column(String(64), index=True)
    notification_type: Mapped[str] = mapped_column(String(32), index=True)
    channel: Mapped[str] = mapped_column(String(32))  # wechat_subscribe / in_site
    subscription_template_id: Mapped[str] = mapped_column(String(64))

    # 站内通知字段（订阅消息字段内容序列化为 JSON 存 subscription_fields_json）
    title: Mapped[str | None] = mapped_column(String(128), nullable=True)
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    action_text: Mapped[str | None] = mapped_column(String(16), nullable=True)
    subscription_fields_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    fact_fields_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    status: Mapped[str] = mapped_column(String(16), default=STATUS_DRAFT, index=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )
