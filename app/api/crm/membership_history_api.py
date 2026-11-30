"""会籍历史与企业时间轴接口。

- `GET /api/crm/memberships/{id}/history` —— 单个会籍的变更历史（**游标分页**）
- `GET /api/crm/companies/{company_id}/membership-timeline` —— 企业全部会籍的
  时间轴事件（**从 `crm_change_log` 推导**，不另建表）

权限码：`crm.membership.read`。

**错误口径**：

| 情形 | HTTP | code |
|---|---|---|
| 无 `crm.membership.read` | 403 | `permission_denied` |
| 会籍/企业不在数据范围内（越界） | 404 | `membership_not_found` / `company_not_found` |
| `limit` 越界（0 / 101） | 422 | FastAPI 校验体 |
| 游标非法 | 422 | `invalid_cursor` |
"""

from __future__ import annotations

import base64
import binascii
import json
from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_employee, get_session
from app.core.errors import error_body
from app.crm.change_log import (
    CrmChangeLog,
    OBJECT_TYPE_MEMBERSHIP,
    change_log_available,
)
from app.crm.membership_timeline import derive_company_timeline
from app.crm.models import Company, Membership
from app.crm.permissions import PERM_CRM_MEMBERSHIP_READ, IamProvider, Principal
from app.iam.models import Employee

router = APIRouter(prefix="/api/crm", tags=["crm-membership-history"])

#: 游标分页的默认/最大条数
DEFAULT_LIMIT = 20
MAX_LIMIT = 100


def get_iam_provider(request: Request) -> IamProvider:
    """从 app.state 取 IAM 桩（S2-IAM 合入后换实现即可，接口层不动）。"""
    provider = getattr(request.app.state, "iam_provider", None)
    if provider is None:
        from app.crm.permissions import MockIamProvider

        provider = MockIamProvider()
        request.app.state.iam_provider = provider
    return provider


def require_change_log(session: Session):
    """`crm_change_log` 表不在 ⇒ 503（而不是 500 的裸 SQL 报错）。

    ⚠️ 生产上这张表由「**企业变更历史**」工单的迁移建 ⇒ ⇒ 本单不复制它
    （见 `app/crm/change_log.py` 的说明）⇒ ⇒ 没合入时给出**说清原因**的 503。
    """
    if change_log_available(session):
        return None
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content=error_body(
            "change_log_unavailable",
            "crm_change_log 表不存在 ⇒ 请先合入「企业变更历史」工单并执行 alembic upgrade head",
        ),
    )


def require_permission(
    principal: Principal, permission: str = PERM_CRM_MEMBERSHIP_READ
):
    """无权限 ⇒ 403（返回体与仓库其它接口一致：`{code, message}`）。"""
    if not principal.has(permission):
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content=error_body("permission_denied", f"缺少权限码 {permission}"),
        )
    return None


def _encode_cursor(created_at: datetime, entry_id: str) -> str:
    raw = json.dumps(
        {"t": created_at.isoformat(), "i": entry_id}, separators=(",", ":")
    ).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _decode_cursor(cursor: str) -> tuple[datetime, str]:
    """解析游标；非法 ⇒ 422（**不**静默当成第一页）。"""
    try:
        padding = "=" * (-len(cursor) % 4)
        raw = base64.urlsafe_b64decode(cursor + padding)
        data = json.loads(raw)
        return datetime.fromisoformat(data["t"]), str(data["i"])
    except (ValueError, KeyError, TypeError, binascii.Error) as exc:
        raise InvalidCursorError() from exc


class InvalidCursorError(Exception):
    """游标非法（⇒ 422）。"""


@router.get("/memberships/{membership_id}/history")
def membership_history(
    membership_id: str,
    request: Request,
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    cursor: str | None = Query(None),
    employee: Employee = Depends(get_current_employee),
    session: Session = Depends(get_session),
):
    """某个会籍的变更历史（**倒序**，游标分页）。

    响应：`{"items": [...], "next_cursor": "..." | null}`
    每条明细：`id`、`date`、`action`、`before`、`after`、`actor`、`reason`、
    `operation_id`。
    """
    provider: IamProvider = get_iam_provider(request)
    principal = provider.principal_for(employee)
    denied = require_permission(principal)
    if denied is not None:
        return denied
    unavailable = require_change_log(session)
    if unavailable is not None:
        return unavailable

    membership = session.get(Membership, membership_id)
    if membership is None or not principal.in_scope(
        membership.org_id, membership.site_id
    ):
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content=error_body("membership_not_found", "未找到该会籍"),
        )

    stmt = (
        select(CrmChangeLog)
        .where(
            CrmChangeLog.object_type == OBJECT_TYPE_MEMBERSHIP,
            CrmChangeLog.object_id == membership_id,
            CrmChangeLog.deleted_at.is_(None),
        )
        .order_by(CrmChangeLog.created_at.desc(), CrmChangeLog.id.desc())
    )
    if cursor:
        try:
            cursor_time, cursor_id = _decode_cursor(cursor)
        except InvalidCursorError:
            return JSONResponse(
                status_code=422,  # HTTP_422_UNPROCESSABLE_ENTITY（新版 starlette 已改名）
                content=error_body("invalid_cursor", "游标非法"),
            )
        # 游标页取**排他侧**：下一批只含比游标更旧的行（不重复游标那一行）
        stmt = stmt.where(
            (CrmChangeLog.created_at < cursor_time)
            | (
                (CrmChangeLog.created_at == cursor_time)
                & (CrmChangeLog.id < cursor_id)
            )
        )
    rows = list(session.execute(stmt.limit(limit + 1)).scalars())

    has_more = len(rows) > limit
    page = rows[:limit]
    next_cursor = (
        _encode_cursor(page[-1].created_at, page[-1].id) if has_more and page else None
    )

    items = []
    for row in page:
        items.append(
            {
                "id": row.id,
                "date": row.created_at.isoformat(),
                "action": row.action,
                "before": json.loads(row.before_data) if row.before_data else None,
                "after": json.loads(row.after_data) if row.after_data else None,
                "actor": {
                    "id": row.actor_id,
                    "type": row.actor_type,
                    "name": row.actor_name,
                },
                "reason": row.reason,
                "operation_id": row.operation_id,
            }
        )
    return {"items": items, "next_cursor": next_cursor}


@router.get("/companies/{company_id}/membership-timeline")
def company_membership_timeline(
    company_id: str,
    request: Request,
    employee: Employee = Depends(get_current_employee),
    session: Session = Depends(get_session),
):
    """企业的会籍时间轴（**正序**）。

    含**已合并**、**已软删除**的会籍；合并目标**不继承**来源会籍的事件。

    响应：`{"items": [{"date", "event", "membership_id", "from_tier", "to_tier", "note"}]}`
    """
    provider: IamProvider = get_iam_provider(request)
    principal = provider.principal_for(employee)
    denied = require_permission(principal)
    if denied is not None:
        return denied
    unavailable = require_change_log(session)
    if unavailable is not None:
        return unavailable

    company = session.get(Company, company_id)
    if company is None or not principal.in_scope(company.org_id, company.site_id):
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content=error_body("company_not_found", "未找到该企业"),
        )

    events = derive_company_timeline(session, company_id)
    return {"items": [e.as_dict() for e in events]}
