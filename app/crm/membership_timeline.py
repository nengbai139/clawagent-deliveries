"""企业级会籍时间轴：**从 `crm_change_log` 推导**（不另建事件表）。

事件取值（任务书指定）：

| event | 触发 |
|---|---|
| `created` | 首次开通（create 且 reason 不是 renewal） |
| `renewed` | 续约（create + reason=renewal） |
| `upgraded` | 档位变高（同一会籍改 tier，或续约时换到更高档） |
| `downgraded` | 档位变低（同上） |
| `suspended` | 状态变 suspended |
| `resumed` | 状态从 suspended 变回 active |
| `terminated` | 状态变 terminated |
| `expired` | 状态变 expired（日终任务派生） |

**档位顺序**：`flex < standard < premium < strategic`（`app.crm.models.TIER_ORDER`）。

**排序**：按时间**正序**；同一时刻按
`renewed → 升降级 → 状态事件 → 日志ID` 稳定排序。
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.crm.change_log import CrmChangeLog, OBJECT_TYPE_MEMBERSHIP
from app.crm.models import STATUS_ACTIVE, STATUS_EXPIRED, STATUS_SUSPENDED, \
    STATUS_TERMINATED, TIER_ORDER, Membership

logger = logging.getLogger(__name__)

# ---- 事件常量 -------------------------------------------------------------
EVENT_CREATED = "created"
EVENT_RENEWED = "renewed"
EVENT_UPGRADED = "upgraded"
EVENT_DOWNGRADED = "downgraded"
EVENT_SUSPENDED = "suspended"
EVENT_RESUMED = "resumed"
EVENT_TERMINATED = "terminated"
EVENT_EXPIRED = "expired"

#: 同一时刻的排序权重（renewed → 升降级 → 状态事件）
_RANK = {
    EVENT_RENEWED: 0,
    EVENT_CREATED: 1,
    EVENT_UPGRADED: 2,
    EVENT_DOWNGRADED: 2,
    EVENT_SUSPENDED: 3,
    EVENT_RESUMED: 3,
    EVENT_TERMINATED: 3,
    EVENT_EXPIRED: 3,
}

#: 状态迁移 ⇒ 事件
_STATUS_EVENT = {
    STATUS_SUSPENDED: EVENT_SUSPENDED,
    STATUS_TERMINATED: EVENT_TERMINATED,
    STATUS_EXPIRED: EVENT_EXPIRED,
}


@dataclass(frozen=True)
class TimelineEvent:
    """时间轴上的一条事件。"""

    date: datetime
    event: str
    membership_id: str
    from_tier: str | None = None
    to_tier: str | None = None
    note: str | None = None
    #: 排序用（同一条日志可能产出多个事件 ⇒ 用 sub_index 稳定排序）
    log_id: str = ""
    log_created_at: datetime = field(default_factory=lambda: datetime.min)

    def as_dict(self) -> dict:
        return {
            "date": self.date.isoformat() if self.date else None,
            "event": self.event,
            "membership_id": self.membership_id,
            "from_tier": self.from_tier,
            "to_tier": self.to_tier,
            "note": self.note,
        }


def _loads(payload: str | None) -> dict:
    if not payload:
        return {}
    try:
        data = json.loads(payload)
    except (ValueError, TypeError):
        return {}
    return data if isinstance(data, dict) else {}


def tier_rank(tier: str | None) -> int | None:
    """档位序号（未知档位 ⇒ None）。"""
    if tier is None:
        return None
    return TIER_ORDER.get(tier)


def tier_change_event(from_tier: str | None, to_tier: str | None) -> str | None:
    """按档位顺序判定升档/降档；同档或不可判定 ⇒ None（不产生事件）。"""
    old, new = tier_rank(from_tier), tier_rank(to_tier)
    if old is None or new is None or old == new:
        return None
    return EVENT_UPGRADED if new > old else EVENT_DOWNGRADED


def status_change_event(from_status: str | None, to_status: str | None) -> str | None:
    """按状态迁移判定事件；没有对应事件（如变 merged）⇒ None。"""
    if to_status == STATUS_SUSPENDED:
        return EVENT_SUSPENDED
    if from_status == STATUS_SUSPENDED and to_status == STATUS_ACTIVE:
        return EVENT_RESUMED
    return _STATUS_EVENT.get(to_status or "")


def _entry_company(entry: CrmChangeLog, memberships: dict[str, Membership]) -> str | None:
    """这条日志属于哪个企业。

    优先级：快照里的 company_id ⇒ 会籍行上的 company_id。

    ⚠️ **为什么要快照里带 company_id**：会籍被**物理清除**（行没了）时，仍要能
    把它的历史归到原企业 ⇒ 否则「被合并/被清除的会籍历史仍在企业时间轴里」这条
    就不成立。
    """
    for payload in (entry.after_data, entry.before_data):
        company_id = _loads(payload).get("company_id")
        if company_id:
            return str(company_id)
    membership = memberships.get(entry.object_id)
    if membership is not None:
        return membership.company_id
    return None


def _tier_at(
    session: Session,
    membership_id: str,
    at: datetime,
    memberships: dict[str, Membership],
) -> str | None:
    """某条会籍在时刻 `at`（含）之前的档位。

    * 先看它的变更日志（取 ≤ at 的最后一条的 after.tier）；
    * 没有日志 ⇒ 看会籍行上的 tier（行还在的话）。
    """
    stmt = (
        select(CrmChangeLog)
        .where(
            CrmChangeLog.object_type == OBJECT_TYPE_MEMBERSHIP,
            CrmChangeLog.object_id == membership_id,
            CrmChangeLog.created_at <= at,
        )
        .order_by(CrmChangeLog.created_at.desc(), CrmChangeLog.id.desc())
    )
    for entry in session.execute(stmt).scalars():
        after = _loads(entry.after_data)
        tier = after.get("tier")
        if tier:
            return str(tier)
        before = _loads(entry.before_data)
        tier = before.get("tier")
        if tier:
            return str(tier)
    membership = memberships.get(membership_id)
    if membership is None:
        # 会籍不在本企业的会籍集合里（已被合并到别处 / 行被物理清除）
        # ⇒ 直接查库兜底
        membership = session.get(Membership, membership_id)
    if membership is not None:
        return membership.tier
    return None


def derive_company_timeline(
    session: Session, company_id: str
) -> list[TimelineEvent]:
    """推导某个企业的会籍时间轴（**正序**）。

    * 含**已合并**、**已软删除**的会籍（它们的日志照样出现）；
    * 合并目标**不继承**来源会籍的事件（事件始终挂在来源会籍的 id 上）；
    * 同一时刻按 `renewed → 升降级 → 状态事件 → 日志ID` 稳定排序；
    * 同一条日志产出的事件不重复计。

    ⚠️ **会籍被物理清除（行没了）时** ⇒ 靠**日志快照里的 company_id** 归企业
    （快照带 company_id ⇒ 见 `app/crm/membership_history.py::membership_snapshot`）。
    """
    # 该企业的全部会籍（含已合并、已软删除的 ⇒ 不过滤 deleted_at / status）
    memberships: dict[str, Membership] = {
        m.id: m
        for m in session.execute(
            select(Membership).where(Membership.company_id == company_id)
        ).scalars()
    }

    # 候选日志：
    #  ① 该企业会籍的日志（走 object_id 索引）；
    #  ② 快照里带这个 company_id 的日志（会籍被物理清除的情形 ⇒ LIKE 粗筛，
    #     真正的判定仍在 Python 里解析 JSON ⇒ LIKE 只当预筛，不会误判）。
    pattern = f"%company_id%{company_id}%"
    entries = list(
        session.execute(
            select(CrmChangeLog)
            .where(
                CrmChangeLog.object_type == OBJECT_TYPE_MEMBERSHIP,
                (CrmChangeLog.object_id.in_(list(memberships)))
                | CrmChangeLog.after_data.like(pattern)
                | CrmChangeLog.before_data.like(pattern),
            )
            .order_by(CrmChangeLog.created_at.asc(), CrmChangeLog.id.asc())
        ).scalars()
    )

    events: list[TimelineEvent] = []
    seen: set[tuple] = set()

    def emit(event: TimelineEvent) -> None:
        # ⚠️ 去重键**含 log_id** ⇒ 同一条日志产出的**不同**事件（续约的
        #    `renewed` + `upgraded`）都保留 ⇒ ⇒ 而**同一条日志的同一事件**
        #    只计一次。
        key = (
            event.log_id,
            event.event,
            event.membership_id,
            event.from_tier,
            event.to_tier,
        )
        if key in seen:
            return
        seen.add(key)
        events.append(event)

    for entry in entries:
        if _entry_company(entry, memberships) != company_id:
            continue
        before = _loads(entry.before_data)
        after = _loads(entry.after_data)
        created_at = entry.created_at

        if entry.action == "create":
            tier = after.get("tier")
            renewal_of = after.get("renewal_of_id")
            if entry.reason == "renewal" or renewal_of:
                # 续约：旧会籍档位 vs 新会籍档位
                old_tier = (
                    _tier_at(session, str(renewal_of), created_at, memberships)
                    if renewal_of
                    else None
                )
                emit(
                    TimelineEvent(
                        date=created_at,
                        event=EVENT_RENEWED,
                        membership_id=entry.object_id,
                        from_tier=old_tier,
                        to_tier=tier,
                        note=entry.reason or "renewal",
                        log_id=entry.id,
                        log_created_at=created_at,
                    )
                )
                change = tier_change_event(old_tier, tier)
                if change:
                    emit(
                        TimelineEvent(
                            date=created_at,
                            event=change,
                            membership_id=entry.object_id,
                            from_tier=old_tier,
                            to_tier=tier,
                            note="renewal",
                            log_id=entry.id,
                            log_created_at=created_at,
                        )
                    )
            else:
                emit(
                    TimelineEvent(
                        date=created_at,
                        event=EVENT_CREATED,
                        membership_id=entry.object_id,
                        from_tier=None,
                        to_tier=tier,
                        note="created",
                        log_id=entry.id,
                        log_created_at=created_at,
                    )
                )
            continue

        if entry.action == "update":
            old_tier = before.get("tier")
            new_tier = after.get("tier")
            change = tier_change_event(old_tier, new_tier)
            if change:
                emit(
                    TimelineEvent(
                        date=created_at,
                        event=change,
                        membership_id=entry.object_id,
                        from_tier=old_tier,
                        to_tier=new_tier,
                        note=entry.reason,
                        log_id=entry.id,
                        log_created_at=created_at,
                    )
                )
            old_status = before.get("status")
            new_status = after.get("status")
            status_event = status_change_event(old_status, new_status)
            if status_event:
                emit(
                    TimelineEvent(
                        date=created_at,
                        event=status_event,
                        membership_id=entry.object_id,
                        from_tier=None,
                        to_tier=None,
                        note=entry.reason,
                        log_id=entry.id,
                        log_created_at=created_at,
                    )
                )
            continue

        # 其它 action（如 merge）不产生时间轴事件，只在 history 里可见

    events.sort(
        key=lambda e: (
            e.date,
            _RANK.get(e.event, 9),
            e.log_created_at,
            e.log_id,
        )
    )
    return events


def membership_timeline_payload(events: list[TimelineEvent]) -> list[dict]:
    """时间轴事件的响应体（列：date、event、membership_id、from_tier、to_tier、note）。"""
    return [e.as_dict() for e in events]
