"""会籍档位变更轨迹（订单 #2889 / S2-CRM-043）。

覆盖任务书的**三条验收标准**（逐条对应，见 README §8）：

1. `test_renewal_upgrade_emits_two_events` —— 续约升档 ⇒ 时间轴出现
   `renewed` 与 `upgraded` **两个**事件；
2. `test_daily_rerun_same_state_is_noop` —— 日终任务重复运行且状态未变 ⇒
   **不产生新历史**；
3. `test_merged_membership_history_remains` —— 被合并会籍的历史**仍**出现在
   企业时间轴里。

另外覆盖：降档、同档续约、状态事件、权限（403）、数据范围（404）、游标分页
（默认 20 / 最大 100 / 非法游标 422）、字段留痕快照。

⚠️ **全部数据都是虚构的**（企业名/合同号/金额都是编的），不含任何真实信息。
"""

from __future__ import annotations

from datetime import date, datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.crm.change_log import CrmChangeLog
from app.crm.membership_service import (
    create_membership,
    merge_membership,
    renew_membership,
    run_daily_status_sync,
    update_membership,
)
from app.crm.models import (
    STATUS_ACTIVE,
    STATUS_EXPIRED,
    STATUS_MERGED,
    STATUS_SUSPENDED,
    Company,
    Membership,
)
from app.crm.permissions import CrossOrgIamProvider, DenyIamProvider

ORG_ID = "org-001"
SITE_ID = "site-001"
TODAY = date(2026, 11, 30)


# ---------------------------------------------------------------------------
# 夹具
# ---------------------------------------------------------------------------


@pytest.fixture()
def company(db_session: Session) -> Company:
    """虚构会员企业。"""
    row = Company(
        org_id=ORG_ID,
        site_id=SITE_ID,
        name="虚构科技有限公司",
        credit_code="FICTIVE-0001",
        created_by="test",
    )
    db_session.add(row)
    db_session.commit()
    db_session.refresh(row)
    db_session.expunge(row)
    return row


@pytest.fixture()
def employee_token(client: TestClient, employee) -> str:
    """当前登录员工的访问令牌（口令登录换的）。"""
    resp = client.post(
        "/api/iam/auth/login",
        json={"username": "zhang.san", "password": "correct-horse-battery"},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


@pytest.fixture()
def auth(employee_token) -> dict:
    return {"Authorization": f"Bearer {employee_token}"}


def _history_rows(session: Session, membership_id: str) -> list[CrmChangeLog]:
    return (
        session.query(CrmChangeLog)
        .filter(
            CrmChangeLog.object_type == "membership",
            CrmChangeLog.object_id == membership_id,
        )
        .all()
    )


def _timeline(client: TestClient, auth: dict, company_id: str) -> list[dict]:
    resp = client.get(f"/api/crm/companies/{company_id}/membership-timeline", headers=auth)
    assert resp.status_code == 200, resp.text
    return resp.json()["items"]


# ---------------------------------------------------------------------------
# 验收标准 1：续约升档 ⇒ renewed + upgraded 两个事件
# ---------------------------------------------------------------------------


def test_renewal_upgrade_emits_two_events(
    client: TestClient, db_session: Session, company: Company, auth: dict, employee
):
    """**验收标准 1**：续约时换到更高档位 ⇒ 时间轴出现 `renewed` 与 `upgraded`。

    断言：
    * 两个事件**各恰有一条**；
    * 两行的会籍标识、档位前后值**一致**；
    * 新档序**高于**旧档。
    """
    old = create_membership(
        db_session,
        company=company,
        tier="standard",
        start_date=date(2025, 1, 1),
        end_date=date(2026, 1, 1),
        seat_count=10,
        annual_fee_fen=1200000,
        contract_id="CT-FICT-2025-001",
        actor=employee,
    )
    renewed = renew_membership(
        db_session,
        previous=old,
        tier="premium",
        start_date=date(2026, 1, 1),
        end_date=date(2027, 1, 1),
        seat_count=20,
        annual_fee_fen=3000000,
        contract_id="CT-FICT-2026-002",
        actor=employee,
    )
    db_session.expunge_all()

    items = _timeline(client, auth, company.id)
    events = [i["event"] for i in items]
    assert events.count("renewed") == 1, items
    assert events.count("upgraded") == 1, items

    renewed_row = next(i for i in items if i["event"] == "renewed")
    upgraded_row = next(i for i in items if i["event"] == "upgraded")

    # 两行的会籍标识、档位前后值一致
    assert renewed_row["membership_id"] == upgraded_row["membership_id"] == renewed.id
    assert renewed_row["from_tier"] == upgraded_row["from_tier"] == "standard"
    assert renewed_row["to_tier"] == upgraded_row["to_tier"] == "premium"
    # 新档序高于旧档（flex < standard < premium < strategic）
    from app.crm.models import TIER_ORDER

    assert TIER_ORDER[renewed_row["to_tier"]] > TIER_ORDER[renewed_row["from_tier"]]

    # 续约创建的新会籍：action=create 且 reason=renewal
    rows = _history_rows(db_session, renewed.id)
    assert len(rows) == 1
    assert rows[0].action == "create"
    assert rows[0].reason == "renewal"


def test_renewal_downgrade_emits_downgraded_event(
    client: TestClient, db_session: Session, company: Company, auth: dict, employee
):
    """续约**降档** ⇒ `renewed` + `downgraded`（不产生 upgraded）。"""
    old = create_membership(
        db_session,
        company=company,
        tier="strategic",
        start_date=date(2025, 1, 1),
        end_date=date(2026, 1, 1),
        actor=employee,
    )
    renew_membership(
        db_session,
        previous=old,
        tier="flex",
        start_date=date(2026, 1, 1),
        end_date=date(2027, 1, 1),
        actor=employee,
    )
    db_session.expunge_all()

    items = _timeline(client, auth, company.id)
    events = [i["event"] for i in items]
    assert events.count("renewed") == 1
    assert events.count("downgraded") == 1
    assert events.count("upgraded") == 0


def test_renewal_same_tier_emits_only_renewed(
    client: TestClient, db_session: Session, company: Company, auth: dict, employee
):
    """续约**同档** ⇒ 只有 `renewed`（不产生升降级）。"""
    old = create_membership(
        db_session,
        company=company,
        tier="premium",
        start_date=date(2025, 1, 1),
        end_date=date(2026, 1, 1),
        actor=employee,
    )
    renew_membership(
        db_session,
        previous=old,
        tier="premium",
        start_date=date(2026, 1, 1),
        end_date=date(2027, 1, 1),
        actor=employee,
    )
    db_session.expunge_all()

    events = [i["event"] for i in _timeline(client, auth, company.id)]
    assert events.count("renewed") == 1
    assert events.count("upgraded") == 0
    assert events.count("downgraded") == 0


def test_same_membership_tier_change_emits_upgraded(
    client: TestClient, db_session: Session, company: Company, auth: dict, employee
):
    """**同一会籍**改 tier（不是续约）⇒ 升档事件。"""
    m = create_membership(
        db_session,
        company=company,
        tier="flex",
        start_date=date(2026, 1, 1),
        end_date=date(2027, 1, 1),
        actor=employee,
    )
    update_membership(db_session, membership=m, actor=employee, tier="strategic")
    db_session.expunge_all()

    events = [i["event"] for i in _timeline(client, auth, company.id)]
    assert events.count("created") == 1
    assert events.count("upgraded") == 1


# ---------------------------------------------------------------------------
# 验收标准 2：日终任务重复运行、状态未变 ⇒ 不产生新历史
# ---------------------------------------------------------------------------


def test_daily_rerun_same_state_is_noop(
    client: TestClient, db_session: Session, company: Company, employee
):
    """**验收标准 2**：日终任务重复运行且状态未变 ⇒ **不产生新历史**。

    断言：
    * 首轮执行后的历史数 N，之后**再执行两次**仍是 N；
    * 行的 id 集合不变（没有新 ID）；
    * 同一个 `operation_id` 重放 ⇒ 返回既有结果（幂等键兜底）。
    """
    m = create_membership(
        db_session,
        company=company,
        tier="standard",
        start_date=date(2026, 1, 1),
        end_date=date(2026, 6, 1),  # 已过期 ⇒ 日终会派生出 expired
        actor=employee,
    )
    membership_id = m.id

    # 首轮：状态真的变了（active → expired）⇒ 写一条历史
    first = run_daily_status_sync(db_session, today=TODAY)
    db_session.expunge_all()
    assert first == [membership_id]

    rows_after_first = _history_rows(db_session, membership_id)
    n = len(rows_after_first)
    assert n == 2, "create + 一次日终状态变化 ⇒ 2 条"
    ids_after_first = {r.id for r in rows_after_first}
    assert {r.action for r in rows_after_first} == {"create", "update"}
    daily_row = next(r for r in rows_after_first if r.action == "update")
    assert daily_row.actor_type == "system", "日终任务派生的状态变化 ⇒ actor_type=system"
    assert daily_row.reason == "daily_status_sync"

    # 再跑两次：状态没真变（已是 expired）⇒ 不写
    second = run_daily_status_sync(db_session, today=TODAY)
    third = run_daily_status_sync(db_session, today=TODAY)
    db_session.expunge_all()
    assert second == []
    assert third == []

    rows_after = _history_rows(db_session, membership_id)
    assert len(rows_after) == n, f"历史条数应仍为 {n}，实际 {len(rows_after)}"
    assert {r.id for r in rows_after} == ids_after_first, "不该出现新的历史行 id"

    # 幂等兜底：同一个 operation_id 再写一次 ⇒ 仍是既有那一行
    from app.crm.change_log import record_change

    again = record_change(
        db_session,
        "membership",
        membership_id,
        "update",
        {"status": STATUS_ACTIVE},
        {"status": STATUS_EXPIRED},
        None,
        reason="daily_status_sync",
        operation_id=daily_row.operation_id,
    )
    db_session.expunge_all()
    assert again.id == daily_row.id
    assert len(_history_rows(db_session, membership_id)) == n


def test_daily_sync_terminated_membership(
    db_session: Session, company: Company, employee
):
    """`terminated_at` 已填 ⇒ 日终派生 `terminated`。"""
    m = create_membership(
        db_session,
        company=company,
        tier="standard",
        start_date=date(2026, 1, 1),
        actor=employee,
    )
    # 只填终止时间（**状态还没改**）⇒ 状态由日终任务派生
    update_membership(
        db_session,
        membership=m,
        actor=employee,
        terminated_at=datetime(2026, 11, 29, tzinfo=timezone.utc),
        terminate_reason="FICT-TERMINATE-1",
    )
    db_session.expunge_all()

    changed = run_daily_status_sync(db_session, today=TODAY)
    assert changed == [m.id]
    db_session.expunge_all()
    # 日终派生的那条 ⇒ actor_type=system（人工改 terminated_at 那条是 user）
    system_row = next(
        r for r in _history_rows(db_session, m.id) if r.actor_type == "system"
    )
    assert system_row.action == "update"
    assert system_row.reason == "daily_status_sync"
    import json

    assert json.loads(system_row.after_data)["status"] == "terminated"


# ---------------------------------------------------------------------------
# 验收标准 3：被合并会籍的历史仍出现在企业时间轴里
# ---------------------------------------------------------------------------


def test_merged_membership_history_remains(
    client: TestClient, db_session: Session, company: Company, auth: dict, employee
):
    """**验收标准 3**：会籍 A 合并到 B ⇒ A 的历史仍在企业时间轴里。

    断言：
    * A 有两条旧日志 ⇒ 企业轴里有 A 的会籍标识与**两条**事件；
    * B **不冒领** A 的历史（B 的事件里没有 A 的那两条）。
    """
    a = create_membership(
        db_session,
        company=company,
        tier="standard",
        start_date=date(2025, 1, 1),
        end_date=date(2026, 1, 1),
        actor=employee,
    )
    b = create_membership(
        db_session,
        company=company,
        tier="premium",
        start_date=date(2025, 6, 1),
        end_date=date(2026, 6, 1),
        actor=employee,
    )
    # A 的一条旧日志（升档）
    update_membership(db_session, membership=a, actor=employee, tier="strategic")
    db_session.expunge_all()

    assert len(_history_rows(db_session, a.id)) == 2

    source = db_session.get(Membership, a.id)
    target = db_session.get(Membership, b.id)
    merge_membership(db_session, source=source, target=target, actor=employee)
    db_session.expunge_all()

    # 合并后源会籍的**行仍保留**（status=merged + merged_into_id）
    merged_row = db_session.get(Membership, a.id)
    assert merged_row.status == STATUS_MERGED
    assert merged_row.merged_into_id == b.id
    db_session.expunge_all()

    items = _timeline(client, auth, company.id)
    a_events = [i for i in items if i["membership_id"] == a.id]
    assert len(a_events) == 2, f"A 的两条事件应仍在时间轴里，实际 {a_events}"
    assert [i["event"] for i in a_events] == ["created", "upgraded"]

    # B 不冒领 A 的历史：A 的两条事件都挂在 A 的 id 上
    b_events = [i for i in items if i["membership_id"] == b.id]
    assert len(b_events) == 1, b_events
    assert b_events[0]["event"] == "created"


def test_soft_deleted_membership_history_remains(
    client: TestClient, db_session: Session, company: Company, auth: dict, employee
):
    """已软删除的会籍 ⇒ 历史仍在企业时间轴里。"""
    m = create_membership(
        db_session,
        company=company,
        tier="standard",
        start_date=date(2026, 1, 1),
        actor=employee,
    )
    db_session.expunge_all()

    row = db_session.get(Membership, m.id)
    row.deleted_at = datetime(2026, 11, 1, tzinfo=timezone.utc)
    db_session.commit()
    db_session.expunge_all()

    items = _timeline(client, auth, company.id)
    assert [i["event"] for i in items] == ["created"]
    assert items[0]["membership_id"] == m.id


# ---------------------------------------------------------------------------
# 状态事件
# ---------------------------------------------------------------------------


def test_status_events_suspended_resumed(
    client: TestClient, db_session: Session, company: Company, auth: dict, employee
):
    """状态变 suspended ⇒ `suspended`；变回 active ⇒ `resumed`。"""
    m = create_membership(
        db_session,
        company=company,
        tier="standard",
        start_date=date(2026, 1, 1),
        actor=employee,
    )
    update_membership(db_session, membership=m, actor=employee, status=STATUS_SUSPENDED)
    update_membership(db_session, membership=m, actor=employee, status=STATUS_ACTIVE)
    db_session.expunge_all()

    events = [i["event"] for i in _timeline(client, auth, company.id)]
    assert events.count("suspended") == 1
    assert events.count("resumed") == 1


def test_status_event_expired(
    client: TestClient, db_session: Session, company: Company, auth: dict, employee
):
    """状态变 expired ⇒ `expired` 事件。"""
    m = create_membership(
        db_session,
        company=company,
        tier="standard",
        start_date=date(2026, 1, 1),
        actor=employee,
    )
    update_membership(db_session, membership=m, actor=employee, status=STATUS_EXPIRED)
    db_session.expunge_all()

    events = [i["event"] for i in _timeline(client, auth, company.id)]
    assert events.count("expired") == 1


def test_terminated_status_event(
    client: TestClient, db_session: Session, company: Company, auth: dict, employee
):
    """状态变 terminated ⇒ `terminated` 事件。"""
    m = create_membership(
        db_session,
        company=company,
        tier="standard",
        start_date=date(2026, 1, 1),
        actor=employee,
    )
    update_membership(db_session, membership=m, actor=employee, status="terminated")
    db_session.expunge_all()

    events = [i["event"] for i in _timeline(client, auth, company.id)]
    assert events.count("terminated") == 1


def test_timeline_is_sorted_ascending(
    client: TestClient, db_session: Session, company: Company, auth: dict, employee
):
    """时间轴按时间**正序**。"""
    m = create_membership(
        db_session,
        company=company,
        tier="standard",
        start_date=date(2026, 1, 1),
        actor=employee,
    )
    update_membership(db_session, membership=m, actor=employee, tier="premium")
    db_session.expunge_all()

    items = _timeline(client, auth, company.id)
    dates = [i["date"] for i in items]
    assert dates == sorted(dates)
    assert len(dates) >= 2


# ---------------------------------------------------------------------------
# 字段留痕（10 个跟踪字段）
# ---------------------------------------------------------------------------


def test_tracked_fields_are_recorded(
    db_session: Session, company: Company, employee
):
    """**注册跟踪字段**：10 个字段都要落在快照里。"""
    from app.crm.membership_history import TRACKED_FIELDS

    assert TRACKED_FIELDS == (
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

    m = create_membership(
        db_session,
        company=company,
        tier="premium",
        start_date=date(2026, 3, 1),
        end_date=date(2027, 3, 1),
        seat_count=25,
        annual_fee_fen=5000000,
        contract_id="CT-FICT-2026-777",
        actor=employee,
    )
    db_session.expunge_all()

    row = _history_rows(db_session, m.id)[0]
    import json

    after = json.loads(row.after_data)
    for field in TRACKED_FIELDS:
        assert field in after, f"快照缺跟踪字段 {field}"
    assert after["tier"] == "premium"
    assert after["seat_count"] == 25
    assert after["annual_fee_fen"] == 5000000
    assert after["contract_id"] == "CT-FICT-2026-777"


def test_update_without_tracked_change_writes_nothing(
    db_session: Session, company: Company, employee
):
    """跟踪字段没变 ⇒ **不写历史**。"""
    m = create_membership(
        db_session,
        company=company,
        tier="standard",
        start_date=date(2026, 1, 1),
        actor=employee,
    )
    db_session.expunge_all()
    n = len(_history_rows(db_session, m.id))

    row = db_session.get(Membership, m.id)
    update_membership(db_session, membership=row, actor=employee, tier="standard")
    db_session.expunge_all()

    assert len(_history_rows(db_session, m.id)) == n


# ---------------------------------------------------------------------------
# 历史接口（游标分页）
# ---------------------------------------------------------------------------


def test_history_endpoint_returns_columns(
    client: TestClient, db_session: Session, company: Company, auth: dict, employee
):
    """历史接口的明细列：id、date、action、before、after、actor、reason、operation_id。"""
    m = create_membership(
        db_session,
        company=company,
        tier="standard",
        start_date=date(2026, 1, 1),
        actor=employee,
    )
    db_session.expunge_all()

    resp = client.get(f"/api/crm/memberships/{m.id}/history", headers=auth)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert "items" in body and "next_cursor" in body
    assert len(body["items"]) == 1
    item = body["items"][0]
    for column in (
        "id",
        "date",
        "action",
        "before",
        "after",
        "actor",
        "reason",
        "operation_id",
    ):
        assert column in item, f"历史明细缺列 {column}"
    assert item["action"] == "create"
    assert item["actor"]["type"] == "user"


def test_history_cursor_pagination(
    client: TestClient, db_session: Session, company: Company, auth: dict, employee
):
    """游标分页：limit 默认 20、最大 100；游标页**排他**（不重复游标项）。"""
    m = create_membership(
        db_session,
        company=company,
        tier="standard",
        start_date=date(2026, 1, 1),
        actor=employee,
    )
    for tier in ("premium", "strategic", "flex"):
        row = db_session.get(Membership, m.id)
        update_membership(db_session, membership=row, actor=employee, tier=tier)
    db_session.expunge_all()

    resp = client.get(f"/api/crm/memberships/{m.id}/history?limit=2", headers=auth)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert len(body["items"]) == 2
    assert body["next_cursor"]

    resp2 = client.get(
        f"/api/crm/memberships/{m.id}/history?limit=2&cursor={body['next_cursor']}",
        headers=auth,
    )
    assert resp2.status_code == 200, resp2.text
    body2 = resp2.json()
    first_ids = {i["id"] for i in body["items"]}
    second_ids = {i["id"] for i in body2["items"]}
    assert not (first_ids & second_ids), "游标页不该重复上一页的行"


def test_history_limit_bounds(
    client: TestClient, db_session: Session, company: Company, auth: dict, employee
):
    """`limit` 端点：1 与 100 合法；0 与 101 ⇒ 422。"""
    m = create_membership(
        db_session,
        company=company,
        tier="standard",
        start_date=date(2026, 1, 1),
        actor=employee,
    )
    db_session.expunge_all()

    assert client.get(f"/api/crm/memberships/{m.id}/history?limit=1", headers=auth).status_code == 200
    assert client.get(f"/api/crm/memberships/{m.id}/history?limit=100", headers=auth).status_code == 200
    assert client.get(f"/api/crm/memberships/{m.id}/history?limit=0", headers=auth).status_code == 422
    assert client.get(f"/api/crm/memberships/{m.id}/history?limit=101", headers=auth).status_code == 422


def test_history_invalid_cursor_returns_422(
    client: TestClient, db_session: Session, company: Company, auth: dict, employee
):
    """非法游标 ⇒ 422（不静默当成第一页）。"""
    m = create_membership(
        db_session,
        company=company,
        tier="standard",
        start_date=date(2026, 1, 1),
        actor=employee,
    )
    db_session.expunge_all()

    resp = client.get(
        f"/api/crm/memberships/{m.id}/history?cursor=not-a-cursor", headers=auth
    )
    assert resp.status_code == 422, resp.text
    assert resp.json()["code"] == "invalid_cursor"


def test_history_default_limit_is_20(
    client: TestClient, db_session: Session, company: Company, auth: dict, employee
):
    """默认 limit = 20（写 25 条 ⇒ 第一页 20 条 + 有 next_cursor）。"""
    m = create_membership(
        db_session,
        company=company,
        tier="standard",
        start_date=date(2026, 1, 1),
        actor=employee,
    )
    tiers = ["flex", "standard", "premium", "strategic"]
    for i in range(24):
        row = db_session.get(Membership, m.id)
        update_membership(
            db_session, membership=row, actor=employee, tier=tiers[i % 4]
        )
    db_session.expunge_all()

    resp = client.get(f"/api/crm/memberships/{m.id}/history", headers=auth)
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["items"]) == 20
    assert body["next_cursor"]


# ---------------------------------------------------------------------------
# 权限与数据范围
# ---------------------------------------------------------------------------


def test_permission_denied_returns_403(
    app, client: TestClient, db_session: Session, company: Company, employee, auth
):
    """无 `crm.membership.read` ⇒ 403。"""
    app.state.iam_provider = DenyIamProvider()
    m = create_membership(
        db_session,
        company=company,
        tier="standard",
        start_date=date(2026, 1, 1),
        actor=employee,
    )
    db_session.expunge_all()

    resp = client.get(f"/api/crm/memberships/{m.id}/history", headers=auth)
    assert resp.status_code == 403, resp.text
    assert resp.json()["code"] == "permission_denied"

    resp2 = client.get(
        f"/api/crm/companies/{company.id}/membership-timeline", headers=auth
    )
    assert resp2.status_code == 403
    assert resp2.json()["code"] == "permission_denied"


def test_out_of_scope_returns_404(
    app, client: TestClient, db_session: Session, company: Company, employee, auth
):
    """越界（数据范围不含该 org）⇒ 404（不泄露资源是否存在）。"""
    app.state.iam_provider = CrossOrgIamProvider()
    m = create_membership(
        db_session,
        company=company,
        tier="standard",
        start_date=date(2026, 1, 1),
        actor=employee,
    )
    db_session.expunge_all()

    resp = client.get(f"/api/crm/memberships/{m.id}/history", headers=auth)
    assert resp.status_code == 404, resp.text
    assert resp.json()["code"] == "membership_not_found"

    resp2 = client.get(
        f"/api/crm/companies/{company.id}/membership-timeline", headers=auth
    )
    assert resp2.status_code == 404
    assert resp2.json()["code"] == "company_not_found"


def test_unauthenticated_returns_401(
    client: TestClient, db_session: Session, company: Company
):
    """没带令牌 ⇒ 401。"""
    m = create_membership(
        db_session,
        company=company,
        tier="standard",
        start_date=date(2026, 1, 1),
        actor=None,
    )
    db_session.expunge_all()
    resp = client.get(f"/api/crm/memberships/{m.id}/history")
    assert resp.status_code == 401


def test_missing_change_log_table_returns_503(
    client: TestClient, db_session: Session, company: Company, auth: dict, employee
):
    """`crm_change_log` 表不在 ⇒ 503（说清原因），而不是 500 的裸 SQL 报错。"""
    from sqlalchemy import text

    m = create_membership(
        db_session,
        company=company,
        tier="standard",
        start_date=date(2026, 1, 1),
        actor=employee,
    )
    db_session.expunge_all()

    # 把桩表删掉 ⇒ 模拟「企业变更历史」工单还没合入
    db_session.execute(text("DROP TABLE crm_change_log"))
    db_session.commit()
    try:
        resp = client.get(f"/api/crm/memberships/{m.id}/history", headers=auth)
        assert resp.status_code == 503, resp.text
        assert resp.json()["code"] == "change_log_unavailable"

        resp2 = client.get(
            f"/api/crm/companies/{company.id}/membership-timeline", headers=auth
        )
        assert resp2.status_code == 503
    finally:
        # PG 共享库 ⇒ 必须补回，否则后续用例 TRUNCATE 会炸
        from app.crm.change_log import ensure_change_log_table

        ensure_change_log_table(db_session.get_bind())


def test_merged_membership_moved_to_other_company_keeps_original_company(
    client: TestClient, db_session: Session, company: Company, auth: dict, employee
):
    """源会籍被合并并**改到别的企业** ⇒ 它的历史**仍归原企业**（合并目标不继承）。"""
    other = Company(
        org_id=ORG_ID,
        site_id=SITE_ID,
        name="虚构另一家公司",
        credit_code="FICTIVE-0002",
        created_by="test",
    )
    db_session.add(other)
    db_session.commit()
    db_session.refresh(other)
    db_session.expunge(other)

    src = create_membership(
        db_session,
        company=company,
        tier="standard",
        start_date=date(2026, 1, 1),
        actor=employee,
    )
    dst = create_membership(
        db_session,
        company=other,
        tier="premium",
        start_date=date(2026, 1, 1),
        actor=employee,
    )
    db_session.expunge_all()

    source = db_session.get(Membership, src.id)
    target = db_session.get(Membership, dst.id)
    merge_membership(db_session, source=source, target=target, actor=employee)
    # 源会籍改挂到目标企业（模拟合并后行被搬走）
    source.company_id = other.id
    db_session.commit()
    db_session.expunge_all()

    # 原企业的时间轴仍能看到源会籍的历史（快照里的 company_id）
    original_items = _timeline(client, auth, company.id)
    assert [i["membership_id"] for i in original_items] == [src.id]

    # 目标企业**不冒领**源会籍的那条历史
    other_items = _timeline(client, auth, other.id)
    assert [i["membership_id"] for i in other_items] == [dst.id]
