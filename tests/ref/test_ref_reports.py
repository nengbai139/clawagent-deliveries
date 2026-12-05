"""报备接口测试（S6-REF-007）。

覆盖任务书里的**四条验收标准**（逐条对应，见 `docs/orders/2913.md`）：

1. 同一报备方当日第 21 单返回 429 ⇒ `test_daily_limit_21st_submission_returns_429`
2. 访问他人报备详情返回 404 ⇒ `test_get_other_reporters_report_returns_404`
3. 撤回 accepted 报备后，其他报备方对同一企业的报备可以被 accepted
   ⇒ `test_withdraw_accepted_report_frees_customer_for_other_reporter`
4. 列表接口中联系人手机号为脱敏格式 ⇒ `test_list_masks_contact_mobile`

身份：**统一身份模块（S2-IAM）本单先用接口桩** ⇒ 测试用平台自己的
`issue_access_token` 签一个带 `reporter_type` 声明的令牌（签发/校验同一套
HS256 工具 ⇒ 令牌是签名校验过的）。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.iam.auth.tokens import issue_access_token
from app.ref.models import RefReport, utcnow
from app.ref.service import day_start


def _auth(settings, subject: str, reporter_type: str = "channel") -> dict:
    """给一个报备方签发访问令牌（桩身份 ⇒ 载荷里带 reporter_type）。"""
    token = issue_access_token(
        employee_id=subject,
        org_id="org-001",
        amr="pwd",
        secret=settings.token_secret,
        ttl_seconds=3600,
        extra_claims={"reporter_type": reporter_type},
    )
    return {"Authorization": f"Bearer {token}"}


def _payload(customer: str, *, mobile: str = "13800001234", product: str = "年卡会员") -> dict:
    return {
        "customer_name": customer,
        "customer_uscc": None,
        "contact_name": "联系人（虚构）",
        "contact_mobile": mobile,
        "intended_product": product,
        "remark": "备注（虚构）",
    }


@pytest.fixture()
def reporter_a(settings):
    return _auth(settings, "chan-001", "channel")


@pytest.fixture()
def reporter_b(settings):
    return _auth(settings, "chan-002", "introducer")


# ---------------------------------------------------------------------------
# 提交报备
# ---------------------------------------------------------------------------


def test_submit_report_returns_status_and_reason_code(client, reporter_a):
    """提交后同步给出归属判定结果（status + reason_code）。"""
    r = client.post("/api/ref/reports", json=_payload("杭州虚构科技有限公司"), headers=reporter_a)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "accepted"
    assert body["reason_code"] == "ATTRIBUTED"
    assert body["id"]
    assert body["submitted_at"]
    assert body["protection_period_end_at"]


def test_submit_report_requires_authentication(client):
    r = client.post("/api/ref/reports", json=_payload("杭州虚构科技有限公司"))
    assert r.status_code == 401
    assert r.json()["code"] == "unauthenticated"


def test_submit_report_with_invalid_token_returns_401(client):
    r = client.post(
        "/api/ref/reports",
        json=_payload("杭州虚构科技有限公司"),
        headers={"Authorization": "Bearer not-a-token"},
    )
    assert r.status_code == 401
    assert r.json()["code"] == "invalid_token"


# ---------------------------------------------------------------------------
# 验收标准 1：同一报备方当日第 21 单返回 429
# ---------------------------------------------------------------------------


def test_daily_limit_21st_submission_returns_429(client, reporter_a, reporter_b, settings):
    """**验收标准 1**：同一报备方当天第 21 单 ⇒ 429。"""
    for i in range(20):
        r = client.post(
            "/api/ref/reports",
            json=_payload(f"虚构企业{i:02d}（杭州）"),
            headers=reporter_a,
        )
        assert r.status_code == 201, r.text

    r = client.post(
        "/api/ref/reports", json=_payload("虚构企业20（杭州）"), headers=reporter_a
    )
    assert r.status_code == 429
    body = r.json()
    assert body["code"] == "DAILY_LIMIT_EXCEEDED"
    assert str(settings.ref_daily_report_limit) in body["message"]

    # 限流是**按报备方**算的 ⇒ 另一个报备方不受影响
    r_other = client.post(
        "/api/ref/reports", json=_payload("虚构企业20（杭州）"), headers=reporter_b
    )
    assert r_other.status_code == 201, r_other.text


def test_daily_limit_counts_withdrawn_reports_too(client, reporter_a, app, settings):
    """撤回**不**退还额度（撤回也是提交过的一单）⇒ 仍占当日名额。"""
    app.state.settings = settings.with_overrides(ref_daily_report_limit=2)
    first = client.post("/api/ref/reports", json=_payload("虚构企业甲"), headers=reporter_a)
    assert first.status_code == 201
    rid = first.json()["id"]
    assert client.post(f"/api/ref/reports/{rid}/withdraw", headers=reporter_a).status_code == 200

    assert (
        client.post("/api/ref/reports", json=_payload("虚构企业乙"), headers=reporter_a).status_code
        == 201
    )
    third = client.post("/api/ref/reports", json=_payload("虚构企业丙"), headers=reporter_a)
    assert third.status_code == 429


# ---------------------------------------------------------------------------
# 验收标准 2：访问他人报备详情返回 404
# ---------------------------------------------------------------------------


def test_get_other_reporters_report_returns_404(client, reporter_a, reporter_b):
    """**验收标准 2**：访问他人报备 ⇒ 404（不泄露这条报备是否存在）。"""
    created = client.post(
        "/api/ref/reports", json=_payload("杭州虚构科技有限公司"), headers=reporter_a
    )
    report_id = created.json()["id"]

    r = client.get(f"/api/ref/reports/{report_id}", headers=reporter_b)
    assert r.status_code == 404
    assert r.json()["code"] == "REPORT_NOT_FOUND"

    # 别人的报备也不该出现在列表里
    listing = client.get("/api/ref/reports", headers=reporter_b)
    assert listing.status_code == 200
    assert listing.json()["items"] == []
    assert listing.json()["total"] == 0


def test_withdraw_other_reporters_report_returns_404(client, reporter_a, reporter_b):
    """撤回别人的报备 ⇒ 404。"""
    created = client.post(
        "/api/ref/reports", json=_payload("杭州虚构科技有限公司"), headers=reporter_a
    )
    report_id = created.json()["id"]
    r = client.post(f"/api/ref/reports/{report_id}/withdraw", headers=reporter_b)
    assert r.status_code == 404
    assert r.json()["code"] == "REPORT_NOT_FOUND"


def test_get_unknown_report_returns_404(client, reporter_a):
    r = client.get("/api/ref/reports/00000000-0000-0000-0000-000000000000", headers=reporter_a)
    assert r.status_code == 404
    assert r.json()["code"] == "REPORT_NOT_FOUND"


# ---------------------------------------------------------------------------
# 验收标准 3：撤回 accepted 报备后，其他报备方对同一企业的报备可以被 accepted
# ---------------------------------------------------------------------------


def test_withdraw_accepted_report_frees_customer_for_other_reporter(
    client, reporter_a, reporter_b
):
    """**验收标准 3**（集成）：A 受理 → B 报同一企业被拒 → A 撤回 → B 再报即被受理。"""
    customer = "杭州虚构科技有限公司"

    # ① A 报备 ⇒ 受理
    a1 = client.post("/api/ref/reports", json=_payload(customer), headers=reporter_a)
    assert a1.status_code == 201, a1.text
    assert a1.json()["status"] == "accepted"
    a1_id = a1.json()["id"]

    # ② B 报同一企业 ⇒ 客户已被别人占用 ⇒ 归属判定不通过
    b1 = client.post("/api/ref/reports", json=_payload(customer), headers=reporter_b)
    assert b1.status_code == 201, b1.text
    assert b1.json()["status"] == "rejected"
    assert b1.json()["reason_code"] == "CUSTOMER_ALREADY_OWNED"

    # ③ A 撤回 ⇒ 释放客户标识
    w = client.post(f"/api/ref/reports/{a1_id}/withdraw", headers=reporter_a)
    assert w.status_code == 200, w.text
    assert w.json()["status"] == "withdrawn"
    assert w.json()["withdrawn_at"]

    # ④ B 再报同一企业 ⇒ 可以被 accepted
    b2 = client.post("/api/ref/reports", json=_payload(customer), headers=reporter_b)
    assert b2.status_code == 201, b2.text
    assert b2.json()["status"] == "accepted"
    assert b2.json()["reason_code"] == "ATTRIBUTED"


def test_accepted_report_cannot_be_modified_but_can_be_withdrawn_then_resubmitted(
    client, reporter_a
):
    """受理之后不能改客户信息 ⇒ 只能撤回后重新提交（重新提交按新的报备时间判定）。"""
    customer = "杭州虚构科技有限公司"
    created = client.post("/api/ref/reports", json=_payload(customer), headers=reporter_a)
    report_id = created.json()["id"]

    # 受理后改客户信息 ⇒ 409
    r = client.put(
        f"/api/ref/reports/{report_id}",
        json={"contact_name": "改过的联系人"},
        headers=reporter_a,
    )
    assert r.status_code == 409
    assert r.json()["code"] == "REPORT_IMMUTABLE_AFTER_ACCEPTED"

    # 撤回后重新提交 ⇒ 新报备时间 & 新的保护期
    assert client.post(f"/api/ref/reports/{report_id}/withdraw", headers=reporter_a).status_code == 200
    again = client.post("/api/ref/reports", json=_payload(customer), headers=reporter_a)
    assert again.status_code == 201
    assert again.json()["id"] != report_id
    assert again.json()["submitted_at"] >= created.json()["submitted_at"]


def test_update_submitted_report_is_allowed(client, reporter_a, session_factory):
    """还没受理（`submitted`）的报备可以改客户信息。"""
    client.post("/api/ref/reports", json=_payload("杭州虚构科技有限公司"), headers=reporter_a)
    # 直接把一条报备置回 `submitted`（模拟归属判定还没出结论的中间态）
    with session_factory() as session:
        report = session.execute(
            select(RefReport).where(RefReport.customer_name == "杭州虚构科技有限公司")
        ).scalar_one()
        report.status = "submitted"
        session.commit()
        report_id = report.id

    r = client.put(
        f"/api/ref/reports/{report_id}",
        json={"contact_name": "改过的联系人（虚构）", "intended_product": "企业空间年卡"},
        headers=reporter_a,
    )
    assert r.status_code == 200, r.text
    assert r.json()["contact"]["name"] == "改过的联系人（虚构）"
    assert r.json()["intended_product"] == "企业空间年卡"


def test_withdraw_converted_report_returns_409(client, reporter_a, session_factory):
    """已转化的报备不能撤回 ⇒ 409。"""
    created = client.post(
        "/api/ref/reports", json=_payload("杭州虚构科技有限公司"), headers=reporter_a
    )
    report_id = created.json()["id"]

    with session_factory() as session:
        report = session.get(RefReport, report_id)
        report.status = "converted"
        report.converted_at = utcnow()
        session.commit()

    r = client.post(f"/api/ref/reports/{report_id}/withdraw", headers=reporter_a)
    assert r.status_code == 409
    assert r.json()["code"] == "REPORT_NOT_WITHDRAWABLE"


def test_withdraw_submitted_report_is_allowed(client, reporter_a):
    """新客户会被归属桩直接受理；已受理且未转化的报备可以撤回。"""
    created = client.post(
        "/api/ref/reports", json=_payload("杭州虚构科技有限公司"), headers=reporter_a
    )
    report_id = created.json()["id"]
    r = client.post(f"/api/ref/reports/{report_id}/withdraw", headers=reporter_a)
    assert r.status_code == 200
    assert r.json()["status"] == "withdrawn"


# ---------------------------------------------------------------------------
# 验收标准 4：列表接口中联系人手机号为脱敏格式
# ---------------------------------------------------------------------------


def test_list_masks_contact_mobile(client, reporter_a):
    """**验收标准 4**：列表里联系人手机号脱敏（138****5678），且不出现明文。"""
    mobile = "13812345678"
    client.post("/api/ref/reports", json=_payload("杭州虚构科技有限公司", mobile=mobile), headers=reporter_a)

    r = client.get("/api/ref/reports", headers=reporter_a)
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 1
    item = body["items"][0]
    assert item["contact"]["mobile"] == "138****5678"
    assert item["contact"]["mobile_masked"] is True
    # 响应体里**不能**出现完整手机号
    assert mobile not in r.text


def test_list_supports_status_filter_and_paging(client, reporter_a, reporter_b):
    """列表按状态过滤 + 分页。"""
    client.post("/api/ref/reports", json=_payload("虚构企业甲"), headers=reporter_a)
    client.post("/api/ref/reports", json=_payload("虚构企业乙"), headers=reporter_a)

    listing = client.get("/api/ref/reports?status=accepted&page=1", headers=reporter_a).json()
    assert listing["total"] == 2
    assert listing["page"] == 1
    assert listing["page_size"] == 20
    assert all(i["status"] == "accepted" for i in listing["items"])

    filtered = client.get("/api/ref/reports?status=withdrawn", headers=reporter_a).json()
    assert filtered["total"] == 0

    page2 = client.get("/api/ref/reports?page=2&page_size=1", headers=reporter_a).json()
    assert page2["total"] == 2
    assert len(page2["items"]) == 1


def test_list_rejects_unknown_status(client, reporter_a):
    r = client.get("/api/ref/reports?status=bogus", headers=reporter_a)
    assert r.status_code == 400
    assert r.json()["code"] == "INVALID_STATUS"


# ---------------------------------------------------------------------------
# 详情与时间线
# ---------------------------------------------------------------------------


def test_detail_contains_status_timeline(client, reporter_a):
    """详情含状态时间线：提交 / 受理 / 保护期截止 / 奖励状态。"""
    created = client.post(
        "/api/ref/reports", json=_payload("杭州虚构科技有限公司"), headers=reporter_a
    )
    report_id = created.json()["id"]

    r = client.get(f"/api/ref/reports/{report_id}", headers=reporter_a)
    assert r.status_code == 200
    body = r.json()
    types = [e["type"] for e in body["timeline"]]
    assert "submitted" in types
    assert "accepted" in types
    assert "protection_period_ended" in types
    assert "reward_changed" in types
    # 时间线按「提交 → 受理 → 保护期截止 → 奖励状态」排
    assert types.index("submitted") < types.index("accepted")
    assert types.index("accepted") < types.index("protection_period_ended")
    assert types.index("protection_period_ended") < types.index("reward_changed")
    assert body["reward_status"] == "none"
    # 详情同样脱敏，响应里不出现原号
    assert body["contact"]["mobile"] == "138****1234"
    assert body["contact"]["mobile_masked"] is True
    assert "13800001234" not in r.text


def test_detail_timeline_marks_protection_period_as_scheduled(client, reporter_a):
    created = client.post(
        "/api/ref/reports", json=_payload("杭州虚构科技有限公司"), headers=reporter_a
    )
    report_id = created.json()["id"]
    body = client.get(f"/api/ref/reports/{report_id}", headers=reporter_a).json()
    protection = next(
        e for e in body["timeline"] if e["type"] == "protection_period_ended"
    )
    assert protection["state"] == "scheduled"
    assert protection["occurred_at"]


# ---------------------------------------------------------------------------
# 规则版本
# ---------------------------------------------------------------------------


def test_rules_version_mismatch_returns_409_and_accept_recovers(client, reporter_a, app, settings):
    """平台升级规则版本后 ⇒ 409 RULE_REACCEPT_REQUIRED；重新同意后可继续提交。"""
    first = client.post(
        "/api/ref/reports", json=_payload("杭州虚构科技有限公司"), headers=reporter_a
    )
    assert first.status_code == 201

    # 平台规则版本升级 ⇒ 报备方还没同意新版本
    app.state.settings = settings.with_overrides(ref_rules_version="2026-02")

    blocked = client.post(
        "/api/ref/reports", json=_payload("杭州虚构科技有限公司2"), headers=reporter_a
    )
    assert blocked.status_code == 409
    assert blocked.json()["code"] == "RULE_REACCEPT_REQUIRED"

    # 客户端自己也带旧版本 ⇒ 同样 409
    blocked2 = client.post(
        "/api/ref/reports",
        json={**_payload("杭州虚构科技有限公司3"), "rules_version": "2026-01"},
        headers=reporter_a,
    )
    assert blocked2.status_code == 409
    assert blocked2.json()["code"] == "RULE_REACCEPT_REQUIRED"

    # 重新同意规则版本 ⇒ 恢复
    accepted = client.post(
        "/api/ref/reports/rules/accept", json={"rules_version": "2026-02"}, headers=reporter_a
    )
    assert accepted.status_code == 200
    assert accepted.json()["rules_version"] == "2026-02"

    ok = client.post(
        "/api/ref/reports", json=_payload("杭州虚构科技有限公司4"), headers=reporter_a
    )
    assert ok.status_code == 201, ok.text


def test_accept_unknown_rules_version_returns_400(client, reporter_a):
    r = client.post(
        "/api/ref/reports/rules/accept", json={"rules_version": "1999-01"}, headers=reporter_a
    )
    assert r.status_code == 400
    assert r.json()["code"] == "RULE_VERSION_UNKNOWN"


# ---------------------------------------------------------------------------
# 报备方类型：渠道方与转介绍人共用同一种账号
# ---------------------------------------------------------------------------


def test_channel_and_introducer_share_the_same_account_type(client, settings):
    """渠道方账号与转介绍人共用同一种账号（只是 reporter_type 不同）。"""
    channel = _auth(settings, "chan-100", "channel")
    introducer = _auth(settings, "intro-100", "introducer")

    r1 = client.post("/api/ref/reports", json=_payload("虚构企业甲"), headers=channel)
    r2 = client.post("/api/ref/reports", json=_payload("虚构企业乙"), headers=introducer)
    assert r1.status_code == 201
    assert r2.status_code == 201

    # 两个报备方的报备互相看不见
    assert client.get("/api/ref/reports", headers=channel).json()["total"] == 1
    assert client.get("/api/ref/reports", headers=introducer).json()["total"] == 1


# ---------------------------------------------------------------------------
# OpenAPI 文档（交付物：docs/api/openapi.json）
# ---------------------------------------------------------------------------


def test_openapi_documents_ref_endpoints_and_error_codes(client):
    """OpenAPI 里能看到本单的四条路由与关键错误码（404 / 409 / 429）。"""
    doc = client.get("/openapi.json").json()
    paths = doc["paths"]

    # 四条路由（+ 撤回报备、重新同意规则两个附加路由）
    assert "post" in paths["/api/ref/reports"]
    assert "get" in paths["/api/ref/reports"]
    assert "get" in paths["/api/ref/reports/{report_id}"]
    assert "post" in paths["/api/ref/reports/{report_id}/withdraw"]

    # 关键错误码有文档
    assert "429" in paths["/api/ref/reports"]["post"]["responses"]
    assert "404" in paths["/api/ref/reports/{report_id}"]["get"]["responses"]
    assert "409" in paths["/api/ref/reports/{report_id}/withdraw"]["post"]["responses"]
    assert (
        "409"
        in paths["/api/ref/reports"]["post"]["responses"]  # RULE_REACCEPT_REQUIRED
    )


# ---------------------------------------------------------------------------
# 跨日切分（订单 #2913 复核返工点）
#
# 评审原话：「复核时发现『每天最多 20 单』的切日算错了：时间每天 0 点到北京
# 8 点之间，前一天的报备方会被算进今天，报备方会被误拦。」
#
# ⇒ ⇒ 下面两条用例把「**北京时间 00:00–08:00 换日**」钉死：
#   ① `day_start` 必须按**本地墙上时间**切（23:59 与次日 00:00 属两天）；
#   ② 接口层：前一天满 20 单 ⇒ 北京时间 00:30 / 07:59 的提交**都要成功**，
#      同一个北京日内的第 21 单仍是 429，次日 00:00 恢复。
# ---------------------------------------------------------------------------

BJ = timezone(timedelta(hours=8))


def _freeze(monkeypatch, moment: datetime) -> None:
    """把 service 里的「当前时刻」钉在 `moment`（UTC 带时区）。"""
    monkeypatch.setattr("app.ref.service.utcnow", lambda: moment)


def test_day_start_cuts_by_local_midnight_not_utc_midnight():
    """`day_start` 必须按**本地墙上时间**切日（⇒ 23:59 与次日 00:00 属两天）。"""
    # 北京 12-01 00:30 ⇒ UTC 11-30 16:30（**UTC 日期还停在前一天**⇒ 就是出 bug 的那个窗口）
    at_0030 = datetime(2026, 11, 30, 16, 30, tzinfo=timezone.utc)
    # 北京 12-01 07:59 ⇒ UTC 11-30 23:59（同一个窗口）
    at_0759 = datetime(2026, 11, 30, 23, 59, tzinfo=timezone.utc)
    # 北京 12-01 23:59 ⇒ UTC 12-01 15:59
    at_2359 = datetime(2026, 12, 1, 15, 59, tzinfo=timezone.utc)
    # 北京 12-02 00:00 ⇒ UTC 12-01 16:00
    next_0000 = datetime(2026, 12, 1, 16, 0, tzinfo=timezone.utc)

    start_0030 = day_start(at_0030, 8)
    start_0759 = day_start(at_0759, 8)
    start_2359 = day_start(at_2359, 8)
    start_next = day_start(next_0000, 8)

    # 00:30 与 07:59 都属于**同一个**北京日 ⇒ 起点相同
    assert start_0030 == start_0759
    # 那个起 = 北京 12-01 00:00 = UTC 11-30 16:00
    assert start_0030 == datetime(2026, 11, 30, 16, 0, tzinfo=timezone.utc)
    # 北京 12-01 23:59 还是同一个北京日 ⇒ 起点不变
    assert start_2359 == start_0030
    # 北京 12-02 00:00 ⇒ **换日** ⇒ 起点 +24h（⇒ 与前一天不是同一天）
    assert start_next == start_0030 + timedelta(days=1)
    assert start_next != start_0030


def test_daily_limit_resets_at_beijing_midnight(client, reporter_a, monkeypatch):
    """**跨日**：北京时间 00:00 换日 ⇒ 前一天的 20 单**不该**算进今天。

    评审给的例子：某报备方北京时间 12-01 提交了 20 单；12-02 00:30 提交当天
    第 1 单 ⇒ **会被返回 429，要到 08:00 之后才恢复**（这是错的）。
    """
    limit = 20

    # ① 前一个北京日（北京时间 11-30 12:00 ⇒ UTC 11-30 04:00）提交满 20 单
    _freeze(monkeypatch, datetime(2026, 11, 30, 4, 0, tzinfo=timezone.utc))
    for i in range(limit):
        r = client.post(
            "/api/ref/reports",
            json=_payload(f"虚构企业前一{i:02d}（杭州）"),
            headers=reporter_a,
        )
        assert r.status_code == 201, r.text

    # ② 北京时间 12-01 00:30（UTC 11-30 16:30）⇒ 当天第 1 单 ⇒ **必须成功**
    _freeze(monkeypatch, datetime(2026, 11, 30, 16, 30, tzinfo=timezone.utc))
    r = client.post("/api/ref/reports", json=_payload("虚构企业甲（杭州）"), headers=reporter_a)
    assert r.status_code == 201, r.text

    # ③ 北京时间 12-01 07:59（UTC 11-30 23:59）⇒ 当天第 2 单 ⇒ **必须成功**
    _freeze(monkeypatch, datetime(2026, 11, 30, 23, 59, tzinfo=timezone.utc))
    r = client.post("/api/ref/reports", json=_payload("虚构企业乙（杭州）"), headers=reporter_a)
    assert r.status_code == 201, r.text

    # ④ 把北京时间 12-01 这一天填到 20 单（当天已 2 单 ⇒ 再 18 单）
    _freeze(monkeypatch, datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc))  # 北京 16:00
    for i in range(limit - 2):
        r = client.post(
            "/api/ref/reports",
            json=_payload(f"虚构企业填{i:02d}（杭州）"),
            headers=reporter_a,
        )
        assert r.status_code == 201, r.text

    # ⑤ 同一个北京日的第 21 单 ⇒ 429（限额对**当天**仍然生效）
    r = client.post("/api/ref/reports", json=_payload("虚构企业第21（杭州）"), headers=reporter_a)
    assert r.status_code == 429, r.text
    assert r.json()["code"] == "DAILY_LIMIT_EXCEEDED"

    # ⑥ 北京时间 12-01 23:59 ⇒ 还是同一个北京日 ⇒ 429
    _freeze(monkeypatch, datetime(2026, 12, 1, 15, 59, tzinfo=timezone.utc))
    r = client.post("/api/ref/reports", json=_payload("虚构企业深夜（杭州）"), headers=reporter_a)
    assert r.status_code == 429, r.text

    # ⑦ 北京时间 12-02 00:00（UTC 12-01 16:00）⇒ **换日** ⇒ 当天第 1 单 ⇒ 成功
    _freeze(monkeypatch, datetime(2026, 12, 1, 16, 0, tzinfo=timezone.utc))
    r = client.post("/api/ref/reports", json=_payload("虚构企业次日（杭州）"), headers=reporter_a)
    assert r.status_code == 201, r.text


def test_mask_mobile_hides_malformed_numbers(client, reporter_a, app, session_factory):
    """畸形号码（非 11 位）⇒ **整串打码**（旧写法会显示「前 3 + 后 4」⇒ 几乎等于明文）。"""
    from app.ref.service import mask_mobile

    assert mask_mobile("13800001234") == "138****1234"     # 规范 11 位：首尾保留
    assert mask_mobile("1380000") == "*******"            # 7 位：整串打码
    assert mask_mobile("138000012") == "*********"        # 9 位：整串打码（不泄漏）
    assert mask_mobile("138 0000 1234") == "138****1234"     # 带分隔符仍是 11 位
    assert mask_mobile("+8613800001234") == "*" * 13         # 带国际区号 13 位 ⇒ 整串打码
    assert mask_mobile(None) is None


def test_lock_reporter_blocks_a_second_transaction(client, reporter_a, session_factory):
    """同一报备方的第二笔事务必须等到第一笔放开行锁。"""
    from sqlalchemy import select, text
    from sqlalchemy.exc import OperationalError

    from app.ref.models import RefReporter
    from app.ref.service import lock_reporter

    created = client.post(
        "/api/ref/reports", json=_payload("杭州虚构科技有限公司"), headers=reporter_a
    )
    assert created.status_code == 201, created.text
    with session_factory() as session:
        reporter_id = session.execute(select(RefReporter.id)).scalar_one()
        if session.get_bind().dialect.name != "postgresql":
            pytest.skip("行锁只在 PostgreSQL 上验证")

    held = session_factory()
    other = session_factory()
    try:
        lock_reporter(held, reporter_id)
        held.flush()
        other.execute(text("SET lock_timeout = '300ms'"))
        with pytest.raises(OperationalError):
            lock_reporter(other, reporter_id)
            other.flush()
    finally:
        held.rollback()
        other.rollback()
        held.close()
        other.close()
