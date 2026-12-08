"""GET /api/crm/interactions —— 互动时间线列表。

游标分页 + 纪要关键字检索 + 待办筛选。完整口径见 docs/orders/2844.md。

错误码：
- 422 `CRM_RANGE_REQUIRED`：未传任何对象 id 且时间范围缺失 / 跨度超 366 天；
- 422 `CRM_CURSOR_INVALID`：坏游标；
- 422 `CRM_Q_INVALID`：关键字 q 去首尾空白后长度不在 2–50。
"""

from __future__ import annotations

import html
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_session
from app.crm.cursor import CursorError, decode_cursor, encode_cursor, keyset_predicate
from app.crm.models import Interaction

router = APIRouter(prefix="/api/crm", tags=["crm-interactions"])

SUMMARY_PREVIEW_CHARS = 120
SNIPPET_CONTEXT_CHARS = 30
MAX_RANGE_SPAN_DAYS = 366


def crm_error(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message}},
    )


def _as_utc(dt: datetime) -> datetime:
    """统一转成 UTC（无时区输入按 UTC 解释）。"""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _escape_like(term: str) -> str:
    """把 `%` / `_` / `\\` 转成字面匹配（配合 `.ilike(..., escape="\\")`）。"""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def build_snippet(summary: str, q: str) -> str | None:
    """取首个命中位置前后各 30 个 Unicode 字符，切片后 HTML 转义，仅命中段保留 <em>。"""
    idx = summary.lower().find(q.lower())
    if idx < 0:
        return None
    start = idx
    end = idx + len(q)
    before = summary[max(0, start - SNIPPET_CONTEXT_CHARS) : start]
    hit = summary[start:end]
    after = summary[end : end + SNIPPET_CONTEXT_CHARS]
    # 先切片、再转义；命中段转义后包 <em> ⇒ 源文里的任何标签（如 <script>）
    # 都会被转义，响应里唯一的原生标签只有 <em>。
    return html.escape(before) + "<em>" + html.escape(hit) + "</em>" + html.escape(after)


@router.get("/interactions")
def list_interactions(
    request: Request,
    session: Session = Depends(get_session),
    cursor: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=50),
    company_id: str | None = Query(default=None),
    contact_id: str | None = Query(default=None),
    owner_user_id: str | None = Query(default=None),
    interaction_types: list[str] | None = Query(default=None, alias="type"),
    occurred_from: datetime | None = Query(default=None),
    occurred_to: datetime | None = Query(default=None),
    lead_id: str | None = Query(default=None),
    opportunity_id: str | None = Query(default=None),
    has_next_action: bool | None = Query(default=None),
    next_action_due_before: datetime | None = Query(default=None),
    q: str | None = Query(default=None),
):
    identity = request.app.state.iam.current_identity()
    org_id = identity.org_id

    # ---- 校验：无对象 id 时，时间范围必填且跨度 ≤ 366 天 ----
    has_object_id = any((company_id, contact_id, lead_id, opportunity_id))
    if not has_object_id:
        if occurred_from is None or occurred_to is None:
            return crm_error(
                422,
                "CRM_RANGE_REQUIRED",
                "未传 company_id / contact_id / lead_id / opportunity_id 时，"
                "occurred_from 与 occurred_to 必填",
            )
        span = _as_utc(occurred_to) - _as_utc(occurred_from)
        if span > timedelta(days=MAX_RANGE_SPAN_DAYS):
            return crm_error(
                422,
                "CRM_RANGE_REQUIRED",
                f"时间范围跨度不能超过 {MAX_RANGE_SPAN_DAYS} 天",
            )

    # ---- 校验：q 去首尾空白后长度 2–50 ----
    keyword = q.strip() if q is not None else None
    if q is not None and not (2 <= len(keyword) <= 50):
        return crm_error(422, "CRM_Q_INVALID", "关键字 q 去首尾空白后长度须在 2–50 之间")

    # ---- owner_user_id=me 解析（IAM 桩）----
    resolved_owner = owner_user_id
    if owner_user_id == "me":
        resolved_owner = identity.user_id

    # ---- 游标解析 ----
    cursor_obj = None
    if cursor:
        try:
            cursor_obj = decode_cursor(cursor)
        except CursorError as exc:
            return crm_error(422, "CRM_CURSOR_INVALID", str(exc))

    # ---- 组装查询：所有查询自动带 org_id、排除软删与已合并 ----
    stmt = select(Interaction).where(
        Interaction.org_id == org_id,
        Interaction.deleted_at.is_(None),
        Interaction.merged_into_id.is_(None),
    )
    if company_id:
        stmt = stmt.where(Interaction.company_id == company_id)
    if contact_id:
        stmt = stmt.where(Interaction.contact_id == contact_id)
    if resolved_owner:
        stmt = stmt.where(Interaction.owner_user_id == resolved_owner)
    if interaction_types:
        stmt = stmt.where(Interaction.type.in_(interaction_types))
    if lead_id:
        stmt = stmt.where(Interaction.lead_id == lead_id)
    if opportunity_id:
        stmt = stmt.where(Interaction.opportunity_id == opportunity_id)
    if has_next_action:
        stmt = stmt.where(Interaction.next_action.is_not(None))
    if occurred_from is not None:
        stmt = stmt.where(Interaction.occurred_at >= _as_utc(occurred_from))
    if occurred_to is not None:
        stmt = stmt.where(Interaction.occurred_at < _as_utc(occurred_to))
    if next_action_due_before is not None:
        stmt = stmt.where(Interaction.next_action_due < _as_utc(next_action_due_before))
    if keyword:
        stmt = stmt.where(
            Interaction.summary.ilike(f"%{_escape_like(keyword)}%", escape="\\")
        )
    if cursor_obj is not None:
        stmt = stmt.where(
            keyset_predicate(Interaction.occurred_at, Interaction.id, cursor_obj)
        )

    stmt = stmt.order_by(
        Interaction.occurred_at.desc(), Interaction.id.desc()
    ).limit(limit + 1)

    rows = list(session.execute(stmt).scalars())
    has_more = len(rows) > limit
    rows = rows[:limit]

    items = []
    for it in rows:
        item = {
            "id": it.id,
            "company_id": it.company_id,
            "contact_id": it.contact_id,
            "contact_name": it.contact_name,
            "type": it.type,
            "occurred_at": it.occurred_at.isoformat(),
            "duration_minutes": it.duration_minutes,
            "summary_preview": it.summary[:SUMMARY_PREVIEW_CHARS],
            "next_action": it.next_action,
            "next_action_due": it.next_action_due.isoformat()
            if it.next_action_due
            else None,
            "owner_user_id": it.owner_user_id,
            "source": it.source,
        }
        if keyword:
            snippet = build_snippet(it.summary, keyword)
            if snippet is not None:
                item["snippet"] = snippet
        items.append(item)

    next_cursor = None
    if has_more and rows:
        last = rows[-1]
        next_cursor = encode_cursor(last.occurred_at, last.id)

    return {"items": items, "next_cursor": next_cursor}
