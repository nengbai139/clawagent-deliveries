"""通用变更历史（`crm_change_log`）的**接口桩**。

⚠️ **这是桩，不是正式实现**（2026-11-30，订单 #2889）：

   任务书写明「`crm_change_log` 与
   `record_change(session, object_type, object_id, action, before, after, actor,
   reason=None, operation_id=None)` 由**企业变更历史工单**提供，未合入时按此
   签名写桩」⇒ ⇒ 本模块就是按这个签名写的桩 ⇒ ⇒ **正式工单合入后**：

     1. 删掉本文件（它带的表由对方的迁移建）；
     2. 把 `app/crm/membership_history.py` 里
        `from app.crm.change_log import record_change` 这一行改成指向对方
        的模块（**只换适配器，业务代码不动**）。

   为此本桩的表**刻意放在独立的 metadata 里**（不并进 `app.core.db.Base`）
   ⇒ ⇒ ① 本单的 Alembic 迁移**不复制** `crm_change_log`（任务书要求），
   ② `tests/iam/test_migrations_match_models.py` 的「迁移链 == 模型」比对
   也不会因为这张桩表而误报。

   表名保持 `crm_change_log` ⇒ 正式工单合入后**表名、列名不变**，只换写入实现。
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import DateTime, Index, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

logger = logging.getLogger(__name__)

#: 对象类型 ⇒ 本单用到的常量
OBJECT_TYPE_MEMBERSHIP = "membership"

#: actor_type 取值
ACTOR_TYPE_USER = "user"
ACTOR_TYPE_SYSTEM = "system"


class ChangeLogBase(DeclarativeBase):
    """桩表自己的 metadata（**不进** `app.core.db.Base`）。"""


class CrmChangeLog(ChangeLogBase):
    """通用变更历史（桩）。"""

    __tablename__ = "crm_change_log"
    __table_args__ = (
        # 按对象查历史（时间倒序）⇒ 走复合索引
        Index("ix_crm_change_log_object_created", "object_type", "object_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    org_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    site_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    object_type: Mapped[str] = mapped_column(String(64), index=True)
    object_id: Mapped[str] = mapped_column(String(36), index=True)
    action: Mapped[str] = mapped_column(String(32))
    before_data: Mapped[str | None] = mapped_column(Text, nullable=True)
    after_data: Mapped[str | None] = mapped_column(Text, nullable=True)
    actor_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    actor_type: Mapped[str] = mapped_column(String(16), default=ACTOR_TYPE_USER)
    actor_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    #: 幂等键：同一个 operation_id 重放 ⇒ 不再写新行（返回既有行）
    # ⚠️ 必须 ≥ 65：日终同步用
    # `daily-status-sync:{uuid}:{YYYY-MM-DD}` = 18+36+1+10 = 65 字符。
    # SQLite 不强制 VARCHAR 长度 ⇒ 内存库测不出；PostgreSQL 会
    # StringDataRightTruncation（订单 #2889 真栈验收踩到）。
    operation_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _new_id() -> str:
    import uuid

    return str(uuid.uuid4())


def normalize_actor(actor: Any) -> tuple[str | None, str, str | None]:
    """把 `actor` 归一成 (actor_id, actor_type, actor_name)。

    允许的写法：

    * `None` ⇒ 系统主体（`actor_type="system"`）——日终任务派生状态变化用它；
    * `str` ⇒ 员工 id（`actor_type="user"`）；
    * `dict` ⇒ `{"id": ..., "type": "user"|"system", "name": ...}`；
    * 有 `.id` 属性的对象（员工模型）⇒ `actor_type="user"`。
    """
    if actor is None:
        return None, ACTOR_TYPE_SYSTEM, "system"
    if isinstance(actor, str):
        return actor, ACTOR_TYPE_USER, None
    if isinstance(actor, dict):
        actor_id = actor.get("id")
        actor_type = str(actor.get("type") or ACTOR_TYPE_USER)
        return actor_id, actor_type, actor.get("name")
    actor_id = getattr(actor, "id", None)
    if actor_id is not None:
        return (
            str(actor_id),
            ACTOR_TYPE_USER,
            getattr(actor, "display_name", None),
        )
    return None, ACTOR_TYPE_SYSTEM, "system"


def _dump(payload: Any) -> str | None:
    if payload is None:
        return None
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)


def record_change(
    session: Session,
    object_type: str,
    object_id: str,
    action: str,
    before: dict | None,
    after: dict | None,
    actor: Any,
    reason: str | None = None,
    operation_id: str | None = None,
) -> CrmChangeLog:
    """写一条变更历史（**桩**）。

    与「企业变更历史」工单的签名完全一致 ⇒ 合入后只换实现，调用方不动。

    * `operation_id` 是**幂等键**：同一个 (object_type, object_id, action,
      operation_id) 重放 ⇒ **不新增行**，直接返回既有行。
    """
    if operation_id:
        from sqlalchemy import select

        existing = session.execute(
            select(CrmChangeLog).where(
                CrmChangeLog.object_type == object_type,
                CrmChangeLog.object_id == object_id,
                CrmChangeLog.action == action,
                CrmChangeLog.operation_id == operation_id,
            )
        ).scalar_one_or_none()
        if existing is not None:
            return existing

    actor_id, actor_type, actor_name = normalize_actor(actor)
    entry = CrmChangeLog(
        id=_new_id(),
        object_type=object_type,
        object_id=object_id,
        action=action,
        before_data=_dump(before),
        after_data=_dump(after),
        actor_id=actor_id,
        actor_type=actor_type,
        actor_name=actor_name,
        reason=reason,
        operation_id=operation_id,
        created_at=_now(),
        updated_at=_now(),
    )
    session.add(entry)
    session.commit()
    session.refresh(entry)
    logger.info(
        "change_log object=%s/%s action=%s actor_type=%s operation_id=%s",
        object_type,
        object_id,
        action,
        actor_type,
        operation_id,
    )
    return entry


def ensure_change_log_table(engine) -> None:
    """本地/测试建桩表（生产由正式工单的迁移建 ⇒ 不用调）。"""
    ChangeLogBase.metadata.create_all(engine)


def change_log_available(session: Session) -> bool:
    """`crm_change_log` 表在不在（生产由「企业变更历史」工单的迁移建）。"""
    from sqlalchemy import inspect

    try:
        return inspect(session.get_bind()).has_table(CrmChangeLog.__tablename__)
    except Exception:  # noqa: BLE001 —— 探针失败按「不可用」处理，不影响主流程
        return False


def list_changes(
    session: Session,
    *,
    object_type: str,
    object_ids: list[str] | None = None,
    limit: int | None = None,
) -> list[CrmChangeLog]:
    """按对象取变更历史（时间倒序）。"""
    from sqlalchemy import select

    stmt = select(CrmChangeLog).where(CrmChangeLog.object_type == object_type)
    if object_ids is not None:
        if not object_ids:
            return []
        stmt = stmt.where(CrmChangeLog.object_id.in_(object_ids))
    stmt = stmt.order_by(CrmChangeLog.created_at.desc(), CrmChangeLog.id.desc())
    if limit is not None:
        stmt = stmt.limit(limit)
    return list(session.execute(stmt).scalars())
