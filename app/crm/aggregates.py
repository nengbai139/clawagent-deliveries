"""企业 360 概览的**八个聚合查询**。

⚠️ **核心约束（任务书）**：**每个块一条独立的聚合 SQL**、统一过滤
   org_id / site_id / deleted_at、状态与金额口径在同一条 SQL 里算完 ⇒ ⇒
   一次请求的总查询数 = 1（身份）+ 1（企业本身）+ 7（其余块）= **9 ≤ 10**。

   为什么用 `text()` 而不是 ORM 表达式：这几个块要「一条 SQL 同时算出
   计数 + 金额合计 + 最近/最早的一条」，用 ORM 拼要 3-4 条 round trip ⇒ ⇒
   用 **参数化** 的 `text()`（`:name` 绑定参数，**不做字符串拼接**）⇒ ⇒
   一块一条语句，且 SQL 可直接被评审逐行读。

⚠️ **金额口径**：一律 `coalesce(sum(...), 0)` 的**整数分**；不可见的金额字段
   在**投影层**（app/crm/service.py）被省略，聚合层照常算（口径不因角色改变）。
"""

from __future__ import annotations

import json
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import String, bindparam, select, text
from sqlalchemy.orm import Session
from sqlalchemy.types import ARRAY

from app.crm.enums import SECTION_COMPANY
from app.crm.models import Company
from app.crm.scopes import ScopeContext
from app.core.config import Settings

# ── 公共的 scope 过滤片段（参数化，不做字符串拼接）────────────────────
#   :scope_all_sites = true  ⇒ 本 org 全部站点（员工的 site_id 为空）
#   :scope_all_sites = false ⇒ 只有 :site_ids 里的站点
_SCOPE_SQL = """
      company_id = :company_id
  AND org_id = :org_id
  AND deleted_at IS NULL
  AND (:scope_all_sites OR site_id = ANY(:site_ids))
"""

_SQL_CONTACTS = text(
    f"""
WITH scoped AS (
    SELECT id, name, title, mobile, is_primary, created_at
    FROM crm_contacts
    WHERE {_SCOPE_SQL}
)
SELECT
    (SELECT count(*) FROM scoped) AS total_count,
    p.id AS primary_id,
    p.name AS primary_name,
    p.title AS primary_title,
    p.mobile AS primary_mobile
FROM (SELECT 1) AS one
LEFT JOIN LATERAL (
    SELECT * FROM scoped
    ORDER BY is_primary DESC, created_at DESC, id DESC
    LIMIT 1
) AS p ON TRUE
"""
).bindparams(bindparam("site_ids", type_=ARRAY(String)))

_SQL_MEMBERSHIP = text(
    f"""
WITH scoped AS (
    SELECT id, tier, start_date, end_date, status
    FROM crm_memberships
    WHERE {_SCOPE_SQL}
),
current_membership AS (
    SELECT * FROM scoped
    WHERE status = :active_status
      AND start_date <= :today
      AND end_date >= :today
    ORDER BY start_date DESC, id DESC
    LIMIT 1
)
SELECT
    (SELECT count(*) FROM scoped) AS total_count,
    (SELECT count(*) FROM scoped s
      WHERE NOT EXISTS (SELECT 1 FROM current_membership c WHERE c.id = s.id)
    ) AS history_count,
    c.id AS membership_id,
    c.tier AS tier,
    c.start_date AS start_date,
    c.end_date AS end_date,
    c.status AS status
FROM (SELECT 1) AS one
LEFT JOIN LATERAL (SELECT * FROM current_membership) AS c ON TRUE
"""
).bindparams(bindparam("site_ids", type_=ARRAY(String)))

_SQL_INTERACTIONS = text(
    f"""
WITH scoped AS (
    SELECT id, type, occurred_at, summary
    FROM crm_interactions
    WHERE {_SCOPE_SQL}
)
SELECT
    (SELECT count(*) FROM scoped
      WHERE occurred_at >= :window_start AND occurred_at <= :window_end
    ) AS window_count,
    (SELECT max(occurred_at) FROM scoped) AS last_occurred_at,
    (SELECT json_agg(t ORDER BY t.occurred_at DESC, t.id DESC)
       FROM (SELECT id, type, occurred_at, summary FROM scoped
             ORDER BY occurred_at DESC, id DESC
             LIMIT :recent_limit) AS t
    ) AS recent
"""
).bindparams(bindparam("site_ids", type_=ARRAY(String)))

_SQL_LEADS = text(
    f"""
SELECT count(*) AS open_count
FROM crm_leads
WHERE {_SCOPE_SQL}
  AND status = ANY(:open_statuses)
"""
).bindparams(
    bindparam("site_ids", type_=ARRAY(String)),
    bindparam("open_statuses", type_=ARRAY(String)),
)

_SQL_OPPORTUNITIES = text(
    f"""
WITH scoped AS (
    SELECT id, name, stage, expected_first_year_amount_fen, closed_at
    FROM crm_opportunities
    WHERE {_SCOPE_SQL}
)
SELECT
    (SELECT count(*) FROM scoped WHERE stage = ANY(:open_stages)) AS open_count,
    (SELECT coalesce(sum(expected_first_year_amount_fen), 0) FROM scoped
      WHERE stage = ANY(:open_stages)
    ) AS open_amount_sum,
    w.id AS won_id,
    w.name AS won_name,
    w.stage AS won_stage,
    w.expected_first_year_amount_fen AS won_amount_fen,
    w.closed_at AS won_closed_at
FROM (SELECT 1) AS one
LEFT JOIN LATERAL (
    SELECT * FROM scoped
    WHERE stage = :won_stage
    ORDER BY closed_at DESC NULLS LAST, id DESC
    LIMIT 1
) AS w ON TRUE
"""
).bindparams(
    bindparam("site_ids", type_=ARRAY(String)),
    bindparam("open_stages", type_=ARRAY(String)),
)

_SQL_CONTRACTS = text(
    f"""
WITH scoped AS (
    SELECT id, contract_no, status, amount_fen, start_date, end_date
    FROM crm_contracts
    WHERE {_SCOPE_SQL}
)
SELECT
    (SELECT count(*) FROM scoped WHERE status = ANY(:active_statuses)) AS active_count,
    (SELECT coalesce(sum(amount_fen), 0) FROM scoped
      WHERE status = ANY(:active_statuses)
    ) AS active_amount_sum,
    c.contract_no AS nearest_contract_no,
    c.end_date AS nearest_end_date
FROM (SELECT 1) AS one
LEFT JOIN LATERAL (
    SELECT * FROM scoped
    WHERE status = ANY(:active_statuses) AND end_date >= :today
    ORDER BY end_date ASC, id ASC
    LIMIT 1
) AS c ON TRUE
"""
).bindparams(
    bindparam("site_ids", type_=ARRAY(String)),
    bindparam("active_statuses", type_=ARRAY(String)),
)

_SQL_PAYMENTS = text(
    f"""
WITH scoped AS (
    SELECT id, period_no, status, amount_fen, due_date
    FROM crm_payments
    WHERE {_SCOPE_SQL}
)
SELECT
    (SELECT count(*) FROM scoped WHERE status = ANY(:unpaid_statuses)) AS unpaid_count,
    (SELECT coalesce(sum(amount_fen), 0) FROM scoped
      WHERE status = ANY(:unpaid_statuses)
    ) AS outstanding_total_fen,
    (SELECT count(*) FROM scoped
      WHERE status = ANY(:unpaid_statuses) AND due_date < :today
    ) AS overdue_count,
    (SELECT min(due_date) FROM scoped
      WHERE status = ANY(:unpaid_statuses) AND due_date < :today
    ) AS earliest_overdue_due_date
"""
).bindparams(
    bindparam("site_ids", type_=ARRAY(String)),
    bindparam("unpaid_statuses", type_=ARRAY(String)),
)


def business_today(settings: Settings) -> date:
    """平台业务时区的「今天」（口径里的 D）。"""
    tz = ZoneInfo(settings.crm_overview_business_tz)
    return datetime.now(tz).date()


def mask_mobile(mobile: str | None, settings: Settings) -> str | None:
    """手机号脱敏：``13812345678`` → ``138****5678``（短号全掩）。

    ⚠️ 保留位数来自配置（``APP_CRM_OVERVIEW_MOBILE_MASK_PREFIX_LEN`` /
       ``..._SUFFIX_LEN``）⇒ ⇒ 代码里不写死数字。
    """
    if mobile is None:
        return None
    value = mobile.strip()
    if not value:
        return None
    prefix_len = settings.crm_overview_mobile_mask_prefix_len
    suffix_len = settings.crm_overview_mobile_mask_suffix_len
    if len(value) <= prefix_len + suffix_len:
        return "*" * len(value)
    hidden = len(value) - prefix_len - suffix_len
    return value[:prefix_len] + "*" * hidden + value[-suffix_len:]


def _scope_params(scope: ScopeContext, company_id: str) -> dict:
    return {
        "company_id": company_id,
        "org_id": scope.org_id,
        "scope_all_sites": scope.site_ids is None,
        "site_ids": list(scope.site_ids) if scope.site_ids is not None else [],
    }


# ── 1) 企业本身 ────────────────────────────────────────────────────────
def company_summary(
    session: Session, scope: ScopeContext, company_id: str, settings: Settings
) -> dict | None:
    """企业基础字段 + lifecycle_status + health_score(+at)。

    返回 None ⇒ 企业不在调用者的 org/site 范围内 ⇒ 路由层转 **404**。
    """
    stmt = select(
        Company.id,
        Company.name,
        Company.lifecycle_status,
        Company.health_score,
        Company.health_score_at,
        Company.org_id,
        Company.site_id,
    ).where(
        Company.id == company_id,
        Company.org_id == scope.org_id,
        Company.deleted_at.is_(None),
    )
    if scope.site_ids is not None:
        stmt = stmt.where(Company.site_id.in_(scope.site_ids))
    row = session.execute(stmt).one_or_none()
    if row is None:
        return None
    return {
        "id": row.id,
        "name": row.name,
        "lifecycle_status": row.lifecycle_status,
        "health_score": row.health_score,
        "health_score_at": row.health_score_at,
    }


# ── 2) 联系人 ──────────────────────────────────────────────────────────
def contacts_summary(
    session: Session, scope: ScopeContext, company_id: str, settings: Settings
) -> dict:
    """主联系人（id/姓名/职务/脱敏手机）+ 联系人总数。"""
    row = session.execute(_SQL_CONTACTS, _scope_params(scope, company_id)).one()
    return {
        "primary_contact_id": row.primary_id,
        "primary_contact_name": row.primary_name,
        "primary_contact_title": row.primary_title,
        "primary_contact_mobile_masked": mask_mobile(row.primary_mobile, settings),
        "total_count": int(row.total_count),
    }


# ── 3) 会籍 ────────────────────────────────────────────────────────────
def membership_summary(
    session: Session, scope: ScopeContext, company_id: str, settings: Settings
) -> dict:
    """当前有效会籍 + 历史会籍条数（**不含当前那条**）。"""
    today = business_today(settings)
    params = _scope_params(scope, company_id)
    params["active_status"] = settings.crm_overview_membership_active_status
    params["today"] = today
    row = session.execute(_SQL_MEMBERSHIP, params).one()
    end_date: date | None = row.end_date
    return {
        "tier": row.tier,
        "start_date": row.start_date,
        "end_date": end_date,
        "status": row.status,
        # 到期当天 = 0；已过期 = 负数
        "days_to_end": None if end_date is None else (end_date - today).days,
        "history_count": int(row.history_count),
    }


# ── 4) 互动 ────────────────────────────────────────────────────────────
def interactions_summary(
    session: Session, scope: ScopeContext, company_id: str, settings: Settings
) -> dict:
    """最近 N 条互动 + 窗口期互动次数 + 距最近一次互动的天数。"""
    today = business_today(settings)
    tz = ZoneInfo(settings.crm_overview_business_tz)
    window_days = settings.crm_overview_interaction_window_days
    window_start = datetime.combine(today - timedelta(days=window_days - 1), time.min, tz)
    window_end = datetime.combine(today, time.max, tz)
    params = _scope_params(scope, company_id)
    params["window_start"] = window_start
    params["window_end"] = window_end
    params["recent_limit"] = settings.crm_overview_recent_interactions
    row = session.execute(_SQL_INTERACTIONS, params).one()

    recent_raw = row.recent
    if isinstance(recent_raw, str):
        recent_raw = json.loads(recent_raw)
    preview_len = settings.crm_overview_summary_preview_len
    recent = []
    for item in recent_raw or []:
        summary = item.get("summary")
        preview = None if summary is None else summary[:preview_len]
        recent.append(
            {
                "id": item.get("id"),
                "type": item.get("type"),
                "occurred_at": item.get("occurred_at"),
                "summary_preview": preview,
            }
        )
    last_at: datetime | None = row.last_occurred_at
    return {
        "recent": recent,
        "window_count": int(row.window_count),
        "days_since_last_interaction": None
        if last_at is None
        else (today - last_at.astimezone(tz).date()).days,
    }


# ── 5) 线索 ────────────────────────────────────────────────────────────
def leads_summary(
    session: Session, scope: ScopeContext, company_id: str, settings: Settings
) -> dict:
    """开放线索数。"""
    params = _scope_params(scope, company_id)
    params["open_statuses"] = list(settings.crm_overview_lead_open_statuses)
    row = session.execute(_SQL_LEADS, params).one()
    return {"open_count": int(row.open_count)}


# ── 6) 商机 ────────────────────────────────────────────────────────────
def opportunities_summary(
    session: Session, scope: ScopeContext, company_id: str, settings: Settings
) -> dict:
    """开放商机数 + 开放商机预计首年金额合计 + 最近赢单 1 条。"""
    params = _scope_params(scope, company_id)
    params["open_stages"] = list(settings.crm_overview_opportunity_open_stages)
    params["won_stage"] = settings.crm_overview_opportunity_won_stage
    row = session.execute(_SQL_OPPORTUNITIES, params).one()
    won = None
    if row.won_id is not None:
        won = {
            "id": row.won_id,
            "name": row.won_name,
            "stage": row.won_stage,
            "expected_first_year_amount_fen": row.won_amount_fen,
            "closed_at": row.won_closed_at,
        }
    return {
        "open_count": int(row.open_count),
        "open_expected_first_year_amount_fen": int(row.open_amount_sum),
        "latest_won": won,
    }


# ── 7) 合同 ────────────────────────────────────────────────────────────
def contracts_summary(
    session: Session, scope: ScopeContext, company_id: str, settings: Settings
) -> dict:
    """有效合同数 + 有效合同金额合计 + 最近到期 1 条。"""
    params = _scope_params(scope, company_id)
    params["active_statuses"] = list(settings.crm_overview_contract_active_statuses)
    params["today"] = business_today(settings)
    row = session.execute(_SQL_CONTRACTS, params).one()
    nearest = None
    if row.nearest_contract_no is not None:
        nearest = {
            "contract_no": row.nearest_contract_no,
            "end_date": row.nearest_end_date,
        }
    return {
        "active_count": int(row.active_count),
        "active_amount_fen": int(row.active_amount_sum),
        "nearest_expiring": nearest,
    }


# ── 8) 付款 ────────────────────────────────────────────────────────────
def payments_summary(
    session: Session, scope: ScopeContext, company_id: str, settings: Settings
) -> dict:
    """未结清期次数 / 未结清金额合计 / 逾期期次数 / 最早逾期 due_date。"""
    params = _scope_params(scope, company_id)
    params["unpaid_statuses"] = list(settings.crm_overview_payment_unpaid_statuses)
    params["today"] = business_today(settings)
    row = session.execute(_SQL_PAYMENTS, params).one()
    return {
        "unpaid_count": int(row.unpaid_count),
        "outstanding_total_fen": int(row.outstanding_total_fen),
        "overdue_count": int(row.overdue_count),
        "earliest_overdue_due_date": row.earliest_overdue_due_date,
    }


#: 八个块 → 聚合函数（路由层按这个顺序执行）
SECTION_AGGREGATORS = {
    SECTION_COMPANY: company_summary,
    "contacts": contacts_summary,
    "membership": membership_summary,
    "interactions": interactions_summary,
    "leads": leads_summary,
    "opportunities": opportunities_summary,
    "contracts": contracts_summary,
    "payments": payments_summary,
}
