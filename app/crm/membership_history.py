"""会籍字段留痕：跟踪字段注册表 + 变更写入口。

**跟踪字段（10 个，任务书指定）**：

    tier、start_date、end_date、status、seat_count、annual_fee_fen、
    contract_id、renewal_of_id、terminated_at、terminate_reason

**写入口**：

| 场景 | action | reason | actor_type |
|---|---|---|---|
| 首次开通（create） | `create` | 空 | user |
| 续约（新建会籍） | `create` | `renewal` | user |
| 普通修改（有跟踪字段真变化） | `update` | 可选 | user |
| 日终任务派生的状态变化 | `update` | 可选 | **system** |

**「只有状态真的变化才写」**：`record_membership_update` 会比较 before/after
在跟踪字段上的差异 ⇒ **没有差异就不写**（幂等重跑 ⇒ 历史条数不变）。

⚠️ **对接点**：本模块通过 `app.crm.change_log.record_change` 写入
   `crm_change_log` ⇒ 「企业变更历史」工单合入后**只换那一行 import**。
"""

from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.crm.change_log import OBJECT_TYPE_MEMBERSHIP, record_change
from app.crm.models import Membership

logger = logging.getLogger(__name__)

# ⚠️ **对接点（唯一一处）**：上面的 `from app.crm.change_log import record_change`
#    就是「企业变更历史」工单合入后**唯一要改的一行** ⇒ ⇒
#    `record_change(session, object_type, object_id, action, before, after, actor,
#    reason=None, operation_id=None)` 的**签名与任务书完全一致**（原样 re-export，
#    调用方也能直接 `from app.crm.membership_history import record_change`）。

#: **注册跟踪字段**（顺序即快照里的顺序 ⇒ 便于比对与展示）
TRACKED_FIELDS: tuple[str, ...] = (
    "tier",
    "start_date",
    "end_date",
    "status",
    "seat_count",
    "annual_fee_fen",
    "contract_id",
    "renewal_of_id",
    "terminated_at",
    "terminate_reason",
)

#: 变更动作
ACTION_CREATE = "create"
ACTION_UPDATE = "update"

#: 续约的原因标记
REASON_RENEWAL = "renewal"

#: 日终任务写历史时的 reason
REASON_DAILY_STATUS = "daily_status_sync"


def _jsonify(value: Any) -> Any:
    """把字段值转成**可 JSON 序列化**的形式（日期 ⇒ ISO 字符串）。"""
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return value


def membership_snapshot(membership: Membership | Any) -> dict:
    """会籍的**快照**：跟踪字段 + company_id（用于会籍被物理清除后仍能归企业）。"""
    snap: dict[str, Any] = {}
    for field in TRACKED_FIELDS:
        snap[field] = _jsonify(getattr(membership, field, None))
    # company_id 不在跟踪字段里（改了不应算档位/状态变化），但**必须**带进快照
    # ⇒ 会籍行被物理清除时，仍能从日志快照知道它属于哪个企业。
    snap["company_id"] = getattr(membership, "company_id", None)
    return snap


def diff_tracked(before: dict | None, after: dict | None) -> dict:
    """before/after 在**跟踪字段**上的差异（值不同的字段 ⇒ 旧值）。"""
    before = before or {}
    after = after or {}
    changed: dict[str, Any] = {}
    for field in TRACKED_FIELDS:
        old = before.get(field)
        new = after.get(field)
        if old != new:
            changed[field] = old
    return changed


def record_membership_create(
    session: Session,
    membership: Membership,
    actor: Any,
    *,
    reason: str | None = None,
    operation_id: str | None = None,
) -> Any:
    """写一条**新建**会籍的变更历史（action=create）。

    * 首次开通 ⇒ `reason=None`；
    * 续约（新建会籍）⇒ `reason="renewal"`。
    """
    snapshot = membership_snapshot(membership)
    return record_change(
        session,
        OBJECT_TYPE_MEMBERSHIP,
        membership.id,
        ACTION_CREATE,
        None,
        snapshot,
        actor,
        reason=reason,
        operation_id=operation_id,
    )


def record_membership_renewal(
    session: Session,
    membership: Membership,
    actor: Any,
    *,
    operation_id: str | None = None,
) -> Any:
    """写一条**续约**的变更历史（action=create + reason=renewal）。"""
    return record_membership_create(
        session, membership, actor, reason=REASON_RENEWAL, operation_id=operation_id
    )


def record_membership_update(
    session: Session,
    membership: Membership,
    *,
    before: dict,
    after: dict,
    actor: Any,
    reason: str | None = None,
    operation_id: str | None = None,
) -> Any | None:
    """写一条**修改**会籍的变更历史（action=update）。

    ⚠️ **只有跟踪字段真的变了才写** ⇒ 没有差异返回 `None`（不落库）。
    ⇒ ⇒ 日终任务重复跑、状态没变 ⇒ 历史条数**不变**。
    """
    changed = diff_tracked(before, after)
    if not changed:
        logger.debug(
            "membership %s 无跟踪字段变化 ⇒ 不写历史", membership.id
        )
        return None
    return record_change(
        session,
        OBJECT_TYPE_MEMBERSHIP,
        membership.id,
        ACTION_UPDATE,
        before,
        after,
        actor,
        reason=reason,
        operation_id=operation_id,
    )


def record_membership_daily_status(
    session: Session,
    membership: Membership,
    *,
    before: dict,
    after: dict,
    operation_id: str | None = None,
) -> Any | None:
    """写一条**日终任务派生**的状态变化（actor_type=system）。

    * `actor=None` ⇒ 桩里归一成 `actor_type="system"`；
    * 状态没真变 ⇒ 不写（见 `record_membership_update` 的差异判定）。
    """
    return record_membership_update(
        session,
        membership,
        before=before,
        after=after,
        actor=None,
        reason=REASON_DAILY_STATUS,
        operation_id=operation_id,
    )
