"""会籍的写操作（并同步留痕）。

⚠️ **为什么单独一层**：任务书要求「把会籍对象接入通用变更历史」⇒ ⇒ 留痕
**不能**由接口层零散地写，而要有**集中的写入口** ⇒ ⇒ 业务改动与历史写入在
同一个事务里发生（要么都成，要么都不成）。

各写入口与留痕口径：

| 入口 | 留痕 |
|---|---|
| `create_membership` | action=`create`（首次开通，reason 为空） |
| `renew_membership` | action=`create` + reason=`renewal`（新建续约会籍） |
| `update_membership` | action=`update`（**跟踪字段没变就不写**） |
| `merge_membership` | action=`update`（status → merged + merged_into_id） |
| `run_daily_status_sync` | action=`update`，**actor_type=system**（日终派生） |
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.crm.membership_history import (
    membership_snapshot,
    record_membership_create,
    record_membership_daily_status,
    record_membership_renewal,
    record_membership_update,
)
from app.crm.models import (
    STATUS_ACTIVE,
    STATUS_EXPIRED,
    STATUS_MERGED,
    STATUS_TERMINATED,
    Company,
    Membership,
)

logger = logging.getLogger(__name__)


def _today() -> date:
    return datetime.now(timezone.utc).date()


def create_membership(
    session: Session,
    *,
    company: Company,
    tier: str,
    start_date: date,
    end_date: date | None = None,
    status: str = STATUS_ACTIVE,
    seat_count: int = 1,
    annual_fee_fen: int = 0,
    contract_id: str | None = None,
    actor: Any,
    reason: str | None = None,
    operation_id: str | None = None,
) -> Membership:
    """新建会籍（首次开通）⇒ 留痕 action=create。"""
    membership = Membership(
        org_id=company.org_id,
        site_id=company.site_id,
        company_id=company.id,
        tier=tier,
        start_date=start_date,
        end_date=end_date,
        status=status,
        seat_count=seat_count,
        annual_fee_fen=annual_fee_fen,
        contract_id=contract_id,
        created_by=getattr(actor, "id", None),
    )
    session.add(membership)
    session.flush()
    record_membership_create(
        session, membership, actor, reason=reason, operation_id=operation_id
    )
    session.commit()
    session.refresh(membership)
    return membership


def renew_membership(
    session: Session,
    *,
    previous: Membership,
    tier: str,
    start_date: date,
    end_date: date | None = None,
    status: str = STATUS_ACTIVE,
    seat_count: int = 1,
    annual_fee_fen: int = 0,
    contract_id: str | None = None,
    actor: Any,
    operation_id: str | None = None,
) -> Membership:
    """续约：**新建**一条会籍（`renewal_of_id` 指向旧会籍）⇒ action=create + reason=renewal。

    ⚠️ **续约换档 ⇒ 新会籍的 tier 可以与旧会籍不同** ⇒ 时间轴据此产出
    `renewed` **和** `upgraded`/`downgraded` 两个事件。
    """
    membership = Membership(
        org_id=previous.org_id,
        site_id=previous.site_id,
        company_id=previous.company_id,
        tier=tier,
        start_date=start_date,
        end_date=end_date,
        status=status,
        seat_count=seat_count,
        annual_fee_fen=annual_fee_fen,
        contract_id=contract_id,
        renewal_of_id=previous.id,
        created_by=getattr(actor, "id", None),
    )
    session.add(membership)
    session.flush()
    record_membership_renewal(session, membership, actor, operation_id=operation_id)
    session.commit()
    session.refresh(membership)
    return membership


def update_membership(
    session: Session,
    *,
    membership: Membership,
    actor: Any,
    reason: str | None = None,
    operation_id: str | None = None,
    **changes: Any,
) -> Membership:
    """修改会籍 ⇒ **跟踪字段真的变了才**留痕。"""
    before = membership_snapshot(membership)
    for field, value in changes.items():
        setattr(membership, field, value)
    session.flush()
    after = membership_snapshot(membership)
    record_membership_update(
        session,
        membership,
        before=before,
        after=after,
        actor=actor,
        reason=reason,
        operation_id=operation_id,
    )
    session.commit()
    session.refresh(membership)
    return membership


def merge_membership(
    session: Session,
    *,
    source: Membership,
    target: Membership,
    actor: Any,
    reason: str | None = "merged",
    operation_id: str | None = None,
) -> Membership:
    """把 `source` 合并到 `target`。

    ⚠️ **源会籍的行保留**（status=merged + merged_into_id）⇒ ⇒ 它的历史
    仍能出现在企业时间轴里（任务书验收标准 3）。
    """
    before = membership_snapshot(source)
    source.status = STATUS_MERGED
    source.merged_into_id = target.id
    session.flush()
    after = membership_snapshot(source)
    record_membership_update(
        session,
        source,
        before=before,
        after=after,
        actor=actor,
        reason=reason,
        operation_id=operation_id,
    )
    session.commit()
    session.refresh(source)
    return source


def derive_daily_status(membership: Membership, today: date | None = None) -> str | None:
    """日终任务**派生**出的目标状态（不需要改 ⇒ None）。

    口径（任务书只说「日终任务派生的状态变化」）：

    * `terminated_at` 已填 ⇒ `terminated`；
    * 否则 `end_date` 已过且当前是 `active` ⇒ `expired`。
    """
    today = today or _today()
    if membership.terminated_at is not None:
        if membership.status != STATUS_TERMINATED:
            return STATUS_TERMINATED
        return None
    if (
        membership.end_date is not None
        and membership.end_date < today
        and membership.status == STATUS_ACTIVE
    ):
        return STATUS_EXPIRED
    return None


def run_daily_status_sync(
    session: Session,
    *,
    today: date | None = None,
    operation_id_prefix: str = "daily-status-sync",
) -> list[str]:
    """日终任务：把**派生**状态变化的会籍写进历史（actor_type=system）。

    ⚠️ **幂等**：状态没真变 ⇒ **不写历史**（重跑 ⇒ 历史条数不变）；
    另外 `operation_id` 兜底（同一个 operation_id 重放 ⇒ 只留一条）。
    """
    today = today or _today()
    changed: list[str] = []
    memberships = (
        session.query(Membership)
        .filter(Membership.deleted_at.is_(None))
        .all()
    )
    for membership in memberships:
        target_status = derive_daily_status(membership, today)
        if target_status is None or target_status == membership.status:
            continue
        before = membership_snapshot(membership)
        membership.status = target_status
        session.flush()
        after = membership_snapshot(membership)
        record_membership_daily_status(
            session,
            membership,
            before=before,
            after=after,
            operation_id=f"{operation_id_prefix}:{membership.id}:{today.isoformat()}",
        )
        changed.append(membership.id)
    session.commit()
    return changed
