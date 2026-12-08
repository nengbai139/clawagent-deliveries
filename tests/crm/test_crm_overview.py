"""企业 360 概览接口的用例（订单 2935）。

验收标准逐条对应：
  ① 8 类对象数据一致性 → test_overview_matches_per_table_statistics
  ② 单次请求查询数 ≤10  → test_query_budget_is_at_most_ten
  ③ sales 看不到 payments → test_sales_role_hides_payments
  ④ （性能在 scripts/benchmark_crm_overview.py + docs/orders/2935.md）

⚠️ **期望值怎么来的**：**逐表独立查询**（本文件里的 ORM 查询）⇒ ⇒ 与被测的
   聚合 SQL（app/crm/aggregates.py 的 text() SQL）**异源** ⇒ ⇒ 一致才说明
   聚合口径没跑偏；另有一组「常量期望」用例把关键数字钉死。
"""

from __future__ import annotations

import ast
import os
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select

from app.crm.models import (
    Company,
    Contact,
    Contract,
    Interaction,
    Lead,
    Membership,
    Opportunity,
    Payment,
)
from app.crm.scopes import PERM_COMPANY_READ
from tests.crm.conftest import auth_header
from tests.crm.seed import (
    COMPANY_ID,
    CROSS_ORG_COMPANY_ID,
    ORG_ID,
    OTHER_SITE_COMPANY_ID,
    OTHER_SITE_ID,
    SITE_ID,
)

ROOT = Path(__file__).resolve().parents[2]
OVERVIEW_URL = f"/api/crm/companies/{COMPANY_ID}/overview"


# ── 逐表统计（**独立于被测聚合 SQL** 的期望值）─────────────────────────
def _jsonify(value):
    """把期望值里的 date/datetime 转成响应里的字符串形式（对齐 JSON 序列化）。"""
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _jsonify(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_jsonify(item) for item in value]
    return value


def _scoped(model):
    return [
        model.company_id == COMPANY_ID,
        model.org_id == ORG_ID,
        model.site_id == SITE_ID,
        model.deleted_at.is_(None),
    ]


def _today(settings):
    tz = ZoneInfo(settings.crm_overview_business_tz)
    return datetime.now(tz).date()


def _expected_by_table(session, settings):
    """按表统计出 8 个块的期望值（ORM 逐表查 ⇒ 与聚合 SQL 异源）。"""
    today = _today(settings)
    tz = ZoneInfo(settings.crm_overview_business_tz)
    window_days = settings.crm_overview_interaction_window_days
    window_start = datetime.combine(
        today - timedelta(days=window_days - 1), time.min, tz
    )
    window_end = datetime.combine(today, time.max, tz)

    contacts = list(
        session.execute(select(Contact).where(*_scoped(Contact))).scalars().all()
    )
    primary = sorted(
        contacts, key=lambda c: (c.is_primary, c.created_at, c.id), reverse=True
    )[0] if contacts else None

    memberships = list(
        session.execute(select(Membership).where(*_scoped(Membership))).scalars().all()
    )
    current = [
        m
        for m in memberships
        if m.status == settings.crm_overview_membership_active_status
        and m.start_date <= today <= m.end_date
    ]
    current = sorted(current, key=lambda m: (m.start_date, m.id), reverse=True)[0] if current else None

    interactions = list(
        session.execute(
            select(Interaction)
            .where(*_scoped(Interaction))
            .order_by(Interaction.occurred_at.desc(), Interaction.id.desc())
        ).scalars().all()
    )
    recent = interactions[: settings.crm_overview_recent_interactions]
    window_count = len(
        [i for i in interactions if window_start <= i.occurred_at <= window_end]
    )
    last_at = interactions[0].occurred_at if interactions else None

    leads = list(session.execute(select(Lead).where(*_scoped(Lead))).scalars().all())
    open_leads = [x for x in leads if x.status in settings.crm_overview_lead_open_statuses]

    opps = list(
        session.execute(select(Opportunity).where(*_scoped(Opportunity))).scalars().all()
    )
    open_opps = [
        x for x in opps if x.stage in settings.crm_overview_opportunity_open_stages
    ]
    won = [x for x in opps if x.stage == settings.crm_overview_opportunity_won_stage]
    won.sort(key=lambda x: (x.closed_at is not None, x.closed_at, x.id), reverse=True)
    latest_won = won[0] if won else None

    contracts = list(
        session.execute(select(Contract).where(*_scoped(Contract))).scalars().all()
    )
    active_contracts = [
        x for x in contracts if x.status in settings.crm_overview_contract_active_statuses
    ]
    upcoming = sorted(
        [x for x in active_contracts if x.end_date >= today],
        key=lambda x: (x.end_date, x.id),
    )

    payments = list(
        session.execute(select(Payment).where(*_scoped(Payment))).scalars().all()
    )
    unpaid = [x for x in payments if x.status in settings.crm_overview_payment_unpaid_statuses]
    overdue = [x for x in unpaid if x.due_date < today]

    company = session.execute(
        select(Company).where(
            Company.id == COMPANY_ID,
            Company.org_id == ORG_ID,
            Company.site_id == SITE_ID,
            Company.deleted_at.is_(None),
        )
    ).scalar_one()

    return {
        "company": {
            "id": company.id,
            "name": company.name,
            "lifecycle_status": company.lifecycle_status,
            "health_score": company.health_score,
            "health_score_at": company.health_score_at,
        },
        "contacts": {
            "primary_contact_id": primary.id if primary else None,
            "primary_contact_name": primary.name if primary else None,
            "primary_contact_title": primary.title if primary else None,
            "primary_contact_mobile_masked": (
                primary.mobile[:3] + "*" * (len(primary.mobile) - 7) + primary.mobile[-4:]
                if primary and primary.mobile
                else None
            ),
            "total_count": len(contacts),
        },
        "membership": {
            "tier": current.tier if current else None,
            "start_date": current.start_date if current else None,
            "end_date": current.end_date if current else None,
            "status": current.status if current else None,
            "days_to_end": (current.end_date - today).days if current else None,
            "history_count": len(memberships) - (1 if current else 0),
        },
        "interactions": {
            "recent": [
                {
                    "id": x.id,
                    "type": x.type,
                    "occurred_at": x.occurred_at,
                    "summary_preview": x.summary[: settings.crm_overview_summary_preview_len]
                    if x.summary
                    else None,
                }
                for x in recent
            ],
            "window_count": window_count,
            "days_since_last_interaction": (
                (today - last_at.astimezone(tz).date()).days if last_at else None
            ),
        },
        "leads": {"open_count": len(open_leads)},
        "opportunities": {
            "open_count": len(open_opps),
            "open_expected_first_year_amount_fen": sum(
                x.expected_first_year_amount_fen or 0 for x in open_opps
            ),
            "latest_won": (
                {
                    "id": latest_won.id,
                    "name": latest_won.name,
                    "stage": latest_won.stage,
                    "expected_first_year_amount_fen": latest_won.expected_first_year_amount_fen,
                    "closed_at": latest_won.closed_at,
                }
                if latest_won
                else None
            ),
        },
        "contracts": {
            "active_count": len(active_contracts),
            "active_amount_fen": sum(x.amount_fen for x in active_contracts),
            "nearest_expiring": (
                {"contract_no": upcoming[0].contract_no, "end_date": upcoming[0].end_date}
                if upcoming
                else None
            ),
        },
        "payments": {
            "unpaid_count": len(unpaid),
            "outstanding_total_fen": sum(x.amount_fen for x in unpaid),
            "overdue_count": len(overdue),
            "earliest_overdue_due_date": min((x.due_date for x in overdue), default=None),
        },
    }


# ── 验收标准 ①：8 类对象数据一致性 ────────────────────────────────────
def test_overview_matches_per_table_statistics(crm_client, seeded, session_factory, crm_settings):
    """概览的每个字段 == 逐表统计的结果（异源比对）。"""
    with session_factory() as session:
        expected = _expected_by_table(session, crm_settings)

    response = crm_client.get(OVERVIEW_URL, headers=auth_header(crm_client, "admin"))
    assert response.status_code == 200, response.text
    body = response.json()

    assert body["company"] == _jsonify(expected["company"])
    assert body["contacts"] == _jsonify(expected["contacts"])
    assert body["membership"] == _jsonify(expected["membership"])
    assert body["interactions"] == _jsonify(expected["interactions"])
    assert body["leads"] == _jsonify(expected["leads"])
    assert body["opportunities"] == _jsonify(expected["opportunities"])
    assert body["contracts"] == _jsonify(expected["contracts"])
    assert body["payments"] == _jsonify(expected["payments"])
    assert body["hidden_sections"] == []


def test_overview_matches_constant_expectations(crm_client, seeded, session_factory, crm_settings):
    """把关键数字**钉死**（常量期望 ⇒ 种子与口径都不能悄悄变）。"""
    with session_factory() as session:
        expected = _expected_by_table(session, crm_settings)
    body = crm_client.get(OVERVIEW_URL, headers=auth_header(crm_client, "admin")).json()

    assert body["company"]["name"] == "云岭智能装备（虚构）"
    assert body["company"]["lifecycle_status"] == "active"
    assert body["company"]["health_score"] == 78
    assert body["contacts"]["total_count"] == 3
    assert body["contacts"]["primary_contact_name"] == "陈晓岚（虚构）"
    assert body["contacts"]["primary_contact_mobile_masked"] == "138****1234"
    assert body["membership"]["tier"] == "premium"
    assert body["membership"]["history_count"] == 1
    assert body["membership"]["days_to_end"] == 45
    assert body["interactions"]["window_count"] == 5
    assert len(body["interactions"]["recent"]) == 5
    assert body["interactions"]["days_since_last_interaction"] == 1
    assert body["leads"]["open_count"] == 2
    assert body["opportunities"]["open_count"] == 2
    assert body["opportunities"]["open_expected_first_year_amount_fen"] == 15_500_000
    assert body["opportunities"]["latest_won"]["stage"] == "won"
    assert body["contracts"]["active_count"] == 2
    assert body["contracts"]["active_amount_fen"] == 42_000_000
    assert body["contracts"]["nearest_expiring"]["contract_no"] == "HT-2025-001"
    assert body["payments"]["unpaid_count"] == 3
    assert body["payments"]["outstanding_total_fen"] == 25_000_000
    assert body["payments"]["overdue_count"] == 1
    # 与逐表统计一致（常量只是再钉一遍）
    assert body["payments"] == _jsonify(expected["payments"])


def test_soft_deleted_rows_are_excluded(crm_client, seeded, session_factory):
    """软删除的行不计入任何块（种子里有已删除的联系人/线索/合同）。"""
    with session_factory() as session:
        deleted_contacts = session.execute(
            select(Contact).where(Contact.deleted_at.is_not(None))
        ).scalars().all()
        deleted_leads = session.execute(
            select(Lead).where(Lead.deleted_at.is_not(None))
        ).scalars().all()
        deleted_contracts = session.execute(
            select(Contract).where(Contract.deleted_at.is_not(None))
        ).scalars().all()
    assert deleted_contacts and deleted_leads and deleted_contracts, "种子里应带软删样本"

    body = crm_client.get(OVERVIEW_URL, headers=auth_header(crm_client, "admin")).json()
    assert body["contacts"]["total_count"] == 3
    assert body["contacts"]["primary_contact_id"] != deleted_contacts[0].id
    assert body["leads"]["open_count"] == 2
    assert body["contracts"]["active_count"] == 2


# ── 验收标准 ②：单次请求查询数 ≤10 ────────────────────────────────────
def test_query_budget_is_at_most_ten(crm_client, seeded, engine):
    """**SQLAlchemy 事件计数**：一次请求的语句数 ≤10（含 IAM 的那条）。"""
    headers = auth_header(crm_client, "admin")
    statements: list[str] = []

    def _count(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", _count)
    try:
        response = crm_client.get(OVERVIEW_URL, headers=headers)
    finally:
        event.remove(engine, "before_cursor_execute", _count)

    assert response.status_code == 200, response.text
    print(f"\nobserved_queries={len(statements)}")
    for stmt in statements:
        print("  SQL:", " ".join(stmt.split())[:110])
    assert len(statements) <= 10, f"查询数超预算：{len(statements)} > 10"
    # 接口自报的条数（X-DB-Queries）与外部计数一致
    assert int(response.headers["X-DB-Queries"]) == len(statements)


def test_query_budget_header_is_under_limit_for_every_role(crm_client, seeded):
    """三种角色都 ≤10（sales 少一块 ⇒ 更少）。"""
    counts = {}
    for role in ("admin", "sales", "viewer"):
        response = crm_client.get(OVERVIEW_URL, headers=auth_header(crm_client, role))
        assert response.status_code == 200, response.text
        counts[role] = int(response.headers["X-DB-Queries"])
    print(f"\nqueries per role: {counts}")
    assert all(value <= 10 for value in counts.values())


# ── 验收标准 ③：sales 看不到 payments ────────────────────────────────
def test_sales_role_hides_payments(crm_client, seeded):
    """sales：payments 为 **null**（键保留）+ hidden_sections 含 payments。"""
    body = crm_client.get(OVERVIEW_URL, headers=auth_header(crm_client, "sales")).json()

    assert "payments" in body, "payments 的键必须保留（不是省略）"
    assert body["payments"] is None, "sales 看不到 payments ⇒ 值必须是 null"
    assert "payments" in body["hidden_sections"]
    # 其余块不受影响
    assert body["company"] is not None
    assert body["contacts"] is not None
    assert body["membership"] is not None
    assert body["interactions"] is not None
    assert body["leads"] is not None
    assert body["opportunities"] is not None
    assert body["contracts"] is not None
    # 也不能泄露任何派生值
    assert "outstanding_total_fen" not in json_dumps(body)
    assert "unpaid_count" not in json_dumps(body)


def test_viewer_role_omits_amount_fields(crm_client, seeded):
    """viewer：对象可见，但**金额字段整个不出现**（不是 null）。"""
    body = crm_client.get(OVERVIEW_URL, headers=auth_header(crm_client, "viewer")).json()

    assert body["hidden_sections"] == []
    assert "open_expected_first_year_amount_fen" not in body["opportunities"]
    assert "active_amount_fen" not in body["contracts"]
    assert "outstanding_total_fen" not in body["payments"]
    assert (
        "expected_first_year_amount_fen"
        not in body["opportunities"]["latest_won"]
    )
    # 非金额字段照常
    assert body["opportunities"]["open_count"] == 2
    assert body["contracts"]["active_count"] == 2
    assert body["payments"]["unpaid_count"] == 3


def json_dumps(payload) -> str:
    import json

    return json.dumps(payload, ensure_ascii=False, default=str)


# ── 范围：跨 org / 越站点 ⇒ 404 ─────────────────────────────────────
def test_other_org_company_returns_404(crm_client, seeded):
    response = crm_client.get(
        f"/api/crm/companies/{CROSS_ORG_COMPANY_ID}/overview",
        headers=auth_header(crm_client, "admin"),
    )
    assert response.status_code == 404, response.text
    assert response.json()["detail"]["code"] == "company_not_found"


def test_other_site_company_returns_404(crm_client, seeded):
    """同 org、不同站点 ⇒ 越范围 ⇒ 404。"""
    response = crm_client.get(
        f"/api/crm/companies/{OTHER_SITE_COMPANY_ID}/overview",
        headers=auth_header(crm_client, "admin"),
    )
    assert response.status_code == 404, response.text


def test_unknown_company_returns_404(crm_client, seeded):
    response = crm_client.get(
        "/api/crm/companies/99999999-9999-4999-8999-999999999999/overview",
        headers=auth_header(crm_client, "admin"),
    )
    assert response.status_code == 404, response.text


def test_unauthenticated_request_returns_401(crm_client, seeded):
    assert crm_client.get(OVERVIEW_URL).status_code == 401


# ── 日期口径边界 ──────────────────────────────────────────────────────
def test_membership_days_to_end_is_zero_on_expiry_day(
    crm_client, seeded, session_factory, crm_settings
):
    """到期当天 days_to_end = 0（口径：D 为业务时区当天）。"""
    with session_factory() as session:
        membership = session.execute(
            select(Membership).where(
                Membership.company_id == COMPANY_ID,
                Membership.status == "active",
            )
        ).scalars().one()
        membership.end_date = _today(crm_settings)
        session.commit()

    body = crm_client.get(OVERVIEW_URL, headers=auth_header(crm_client, "admin")).json()
    assert body["membership"]["days_to_end"] == 0


def test_interaction_window_boundary_is_90_days(crm_client, seeded):
    """90 天窗口 = [D-89, D]：第 89 天算、第 90 天不算。"""
    body = crm_client.get(OVERVIEW_URL, headers=auth_header(crm_client, "admin")).json()
    ids = [item["id"] for item in body["interactions"]["recent"]]
    # 第 89 天那条在窗口内 ⇒ 进最近 5 条
    assert "53000000-0000-4000-8000-000000000005" in ids
    # 第 90 天那条在窗口外 ⇒ 不在最近 5 条、也不计入窗口次数
    assert "53000000-0000-4000-8000-000000000006" not in ids
    assert body["interactions"]["window_count"] == 5


# ── 参数载体：环境变量改了行为就变 ───────────────────────────────────
def test_env_parameter_changes_window(crm_client, seeded, monkeypatch, engine, redis_client, provider):
    """``APP_CRM_OVERVIEW_INTERACTION_WINDOW_DAYS=7`` ⇒ 窗口变成 7 天。"""
    from app.core.config import Settings
    from app.main import create_app

    monkeypatch.setenv("APP_CRM_OVERVIEW_INTERACTION_WINDOW_DAYS", "7")
    settings = Settings.from_env()
    assert settings.crm_overview_interaction_window_days == 7
    app = create_app(
        settings=settings,
        engine=engine,
        redis_client=redis_client,
        providers=[provider],
    )
    with TestClient(app) as client:
        body = client.get(OVERVIEW_URL, headers=auth_header(client, "admin")).json()
    assert body["interactions"]["window_count"] == 2  # 只有第 1、5 天两条


def test_env_parameter_changes_recent_interactions(crm_client, seeded, monkeypatch, engine, redis_client, provider):
    """``APP_CRM_OVERVIEW_RECENT_INTERACTIONS=2`` ⇒ 只返回 2 条。"""
    from app.core.config import Settings
    from app.main import create_app

    monkeypatch.setenv("APP_CRM_OVERVIEW_RECENT_INTERACTIONS", "2")
    settings = Settings.from_env()
    app = create_app(
        settings=settings,
        engine=engine,
        redis_client=redis_client,
        providers=[provider],
    )
    with TestClient(app) as client:
        body = client.get(OVERVIEW_URL, headers=auth_header(client, "admin")).json()
    assert len(body["interactions"]["recent"]) == 2


# ── 没有硬编码（AST 扫描）────────────────────────────────────────────
def test_no_hardcoded_thresholds_in_crm_code():
    """AST 扫描：CRM 代码里不出现「写死的阈值数字」（>1 的整数字面量）。

    ⚠️ 口径参数一律来自环境变量（app/core/config.py）⇒ ⇒ 代码里不写死 5 / 90 /
       10 这类数字 ⇒ ⇒ 这条用例就是「没有硬编码」的**机器可复核**证据。
    """
    # ⚠️ **扫描范围**：口径/逻辑模块（聚合、编排、权限、计数、路由）。
    #    `models.py` 不在其中——那里的数字是**列长度**（schema 定义），
    #    不是口径阈值；HTTP 状态码（200/401/403/404…）也允许。
    targets = [
        path
        for path in sorted((ROOT / "app" / "crm").glob("*.py"))
        if path.name != "models.py"
    ] + sorted((ROOT / "app" / "api" / "crm").glob("*.py"))
    allowed = {200, 201, 202, 204, 400, 401, 403, 404, 409, 422, 500}
    assert targets, "没扫到 CRM 模块"
    offenders = []
    for path in targets:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, int):
                if isinstance(node.value, bool) or node.value <= 1:
                    continue
                if node.value in allowed:
                    continue
                offenders.append(
                    f"{path.relative_to(ROOT)}:{node.lineno} 字面量 {node.value}"
                )
    assert not offenders, "CRM 代码里出现了写死的数字：\n" + "\n".join(offenders)


# ── 每块独立会话（顺序 + 并发两种模式都是）────────────────────────────
class _CollectSettings:
    """给 collect_sections 的最小 settings（口径与真实默认值一致）。"""

    crm_overview_recent_interactions = 5
    crm_overview_interaction_window_days = 90
    crm_overview_summary_preview_len = 50
    crm_overview_business_tz = "Asia/Shanghai"
    crm_overview_lead_open_statuses = ("open",)
    crm_overview_opportunity_open_stages = ("open", "negotiating")
    crm_overview_opportunity_won_stage = "won"
    crm_overview_contract_active_statuses = ("active",)
    crm_overview_membership_active_status = "active"
    crm_overview_payment_unpaid_statuses = ("unpaid",)
    crm_overview_mobile_mask_prefix_len = 3
    crm_overview_mobile_mask_suffix_len = 4


def test_parallel_mode_returns_same_payload_and_uses_independent_sessions(
    crm_client, seeded, monkeypatch, engine, redis_client, provider
):
    """并发跑块与顺序跑块**结果完全一致**（每块各用独立会话）。"""
    from app.core.config import Settings
    from app.main import create_app

    monkeypatch.setenv("APP_CRM_OVERVIEW_PARALLEL", "true")
    settings = Settings.from_env()
    assert settings.crm_overview_parallel is True
    app = create_app(
        settings=settings,
        engine=engine,
        redis_client=redis_client,
        providers=[provider],
    )
    with TestClient(app) as client:
        parallel_body = client.get(
            OVERVIEW_URL, headers=auth_header(client, "admin")
        ).json()

    sequential_body = crm_client.get(
        OVERVIEW_URL, headers=auth_header(crm_client, "admin")
    ).json()
    assert parallel_body == sequential_body


@pytest.mark.parametrize("parallel", [False, True], ids=["sequential", "parallel"])
def test_each_section_opens_its_own_session(session_factory, seeded, parallel):
    """每个块都拿到**自己的** Session（顺序与并发两种模式都一样，不是共用一个）。"""
    from app.crm import service
    from app.crm.scopes import Principal, resolve_scope

    created: list = []
    real_factory = session_factory

    def _tracking_factory():
        session = real_factory()
        created.append(session)  # 持有强引用 ⇒ id 不会因释放而被复用
        return session

    with session_factory() as session:
        principal = Principal(
            employee_id="x", org_id=ORG_ID, site_id=SITE_ID, role="admin"
        )
        scope = resolve_scope(session, principal)

    with real_factory() as session:
        sections = service.collect_sections(
            session=session,
            scope=scope,
            company_id=COMPANY_ID,
            settings=_CollectSettings(),
            session_factory=_tracking_factory,
            parallel=parallel,
        )
    assert len(sections) == 7
    assert len(created) == 7, "每个块都必须开一个 Session"
    assert len({id(s) for s in created}) == 7, "每个块的 Session 必须各不相同"


def test_parallel_mode_counts_all_queries(
    crm_client, seeded, monkeypatch, engine, redis_client, provider
):
    """并发模式下跨线程的 SQL 也全部计入（漏计 ⇒ X-DB-Queries < 实际条数）。"""
    from app.core.config import Settings
    from app.main import create_app

    monkeypatch.setenv("APP_CRM_OVERVIEW_PARALLEL", "true")
    settings = Settings.from_env()
    app = create_app(
        settings=settings,
        engine=engine,
        redis_client=redis_client,
        providers=[provider],
    )

    with TestClient(app) as client:
        headers = auth_header(client, "admin")  # 登录 SQL 在装监听器之前 ⇒ 不计数
        statements: list[str] = []

        def _count(conn, cursor, statement, parameters, context, executemany):
            statements.append(statement)

        event.listen(engine, "before_cursor_execute", _count)
        try:
            response = client.get(OVERVIEW_URL, headers=headers)
        finally:
            event.remove(engine, "before_cursor_execute", _count)

    assert response.status_code == 200, response.text
    header = int(response.headers["X-DB-Queries"])
    assert header == len(statements), (
        f"并发模式漏计：X-DB-Queries={header} 实际={len(statements)}"
    )
    assert header <= 10
    assert len(statements) == 9, f"应为 1(IAM)+1(企业)+7(块)=9 条，实际 {len(statements)}"
