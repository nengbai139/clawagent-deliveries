"""GET /api/crm/interactions 的 pytest 用例。

覆盖四项验收标准 + 全部筛选 + org 隔离 + 软删 / 合并排除 + 坏游标。

跑法（需要 PostgreSQL 16，见 docs/orders/2844.md）：
    DATABASE_URL='postgresql+psycopg://app:app@127.0.0.1:55432/member_space_2844' \
        pytest -v tests/crm/test_interactions.py
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

import pytest

from app.crm.cursor import CursorError, decode_cursor, encode_cursor
from tests.crm.factories import (
    DEFAULT_COMPANY,
    DEFAULT_ORG,
    DEFAULT_USER,
    make_contact,
    make_interaction,
    seed_interactions,
)

UTC = timezone.utc
BASE = datetime(2026, 1, 1, 8, 0, 0, tzinfo=UTC)


def _get(client, **params):
    return client.get("/api/crm/interactions", params=params)


def _tags(text: str) -> list[str]:
    return re.findall(r"<[^>]*>", text)


# ---------------------------------------------------------------------------
# 验收标准 1：连续 5 页无重复、无遗漏，同一 occurred_at 有多条记录也正确分页
# ---------------------------------------------------------------------------
def test_five_pages_no_dup_no_gap_and_ties_ordered(client, session_factory):
    rows = []
    # 30 条共享同一 occurred_at（制造跨页同刻），另 70 条时间递增
    for i in range(30):
        rows.append(
            make_interaction(
                occurred_at=BASE, type="call", summary=f"同刻记录 {i}"
            )
        )
    for i in range(1, 71):
        rows.append(
            make_interaction(
                occurred_at=BASE + timedelta(minutes=i),
                type="meeting",
                summary=f"递增记录 {i}",
            )
        )
    seed_interactions(session_factory, rows)

    expected = [it.id for it in sorted(rows, key=lambda it: (it.occurred_at, it.id), reverse=True)]

    got: list[str] = []
    cursor = None
    for _ in range(5):
        params = {"company_id": DEFAULT_COMPANY, "limit": 20}
        if cursor:
            params["cursor"] = cursor
        resp = _get(client, **params)
        assert resp.status_code == 200, resp.text
        body = resp.json()
        got.extend(item["id"] for item in body["items"])
        cursor = body["next_cursor"]

    assert len(got) == 100, f"5 页应取满 100 条，实际 {len(got)}"
    assert len(set(got)) == 100, "出现重复记录"
    assert got == expected, "翻页顺序与 (occurred_at DESC, id DESC) 不一致"
    assert cursor is None, "最后一页 next_cursor 应为 null"


def test_pagination_stops_at_null_cursor(client, session_factory):
    rows = [make_interaction(occurred_at=BASE + timedelta(minutes=i)) for i in range(45)]
    seed_interactions(session_factory, rows)
    expected = [it.id for it in sorted(rows, key=lambda it: (it.occurred_at, it.id), reverse=True)]

    got: list[str] = []
    cursor = None
    pages = 0
    while True:
        params = {"company_id": DEFAULT_COMPANY, "limit": 20}
        if cursor:
            params["cursor"] = cursor
        body = _get(client, **params).json()
        got.extend(item["id"] for item in body["items"])
        pages += 1
        cursor = body["next_cursor"]
        if cursor is None:
            break
    assert pages == 3
    assert got == expected


# ---------------------------------------------------------------------------
# 验收标准 2：无对象 id 且无时间范围 ⇒ 422 CRM_RANGE_REQUIRED
# ---------------------------------------------------------------------------
def test_range_required_when_no_object_id_and_no_range(client):
    resp = _get(client)
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "CRM_RANGE_REQUIRED"


@pytest.mark.parametrize("params", [
    {"occurred_from": BASE.isoformat()},
    {"occurred_to": BASE.isoformat()},
])
def test_range_required_when_only_one_boundary(client, params):
    resp = _get(client, **params)
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "CRM_RANGE_REQUIRED"


def test_range_required_when_span_exceeds_366_days(client):
    resp = _get(
        client,
        occurred_from=BASE.isoformat(),
        occurred_to=(BASE + timedelta(days=367)).isoformat(),
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "CRM_RANGE_REQUIRED"


def test_range_allowed_at_exactly_366_days_and_with_object_id(client):
    assert _get(
        client,
        occurred_from=BASE.isoformat(),
        occurred_to=(BASE + timedelta(days=366)).isoformat(),
    ).status_code == 200
    # 有对象 id 时免范围
    assert _get(client, company_id=DEFAULT_COMPANY).status_code == 200


def test_range_bounds_are_from_inclusive_to_exclusive(client, session_factory):
    rows = [
        make_interaction(occurred_at=BASE - timedelta(seconds=1)),
        make_interaction(occurred_at=BASE),
        make_interaction(occurred_at=BASE + timedelta(days=1)),
    ]
    seed_interactions(session_factory, rows)
    body = _get(
        client,
        occurred_from=BASE.isoformat(),
        occurred_to=(BASE + timedelta(days=1)).isoformat(),
    ).json()
    got = {item["id"] for item in body["items"]}
    assert got == {rows[1].id}  # [from, to)：含 BASE，不含 BASE+1d


# ---------------------------------------------------------------------------
# 验收标准 3：snippet 转义 <script>，只保留 <em>
# ---------------------------------------------------------------------------
def test_snippet_escapes_script_and_keeps_only_em(client, session_factory):
    summary = "<script>alert(1)</script>keyword 需要跟进"
    rows = [make_interaction(summary=summary)]
    seed_interactions(session_factory, rows)

    body = _get(client, company_id=DEFAULT_COMPANY, q="keyword").json()
    assert len(body["items"]) == 1
    snippet = body["items"][0]["snippet"]
    assert snippet is not None
    assert "<script>" not in snippet and "</script>" not in snippet
    assert "&lt;script&gt;" in snippet and "&lt;/script&gt;" in snippet
    assert "<em>keyword</em>" in snippet
    assert _tags(snippet) == ["<em>", "</em>"], f"只允许 <em> 标签，实际：{_tags(snippet)}"


def test_snippet_context_is_30_chars_and_em_matches_hit(client, session_factory):
    q = "命中的词"
    summary = ("前" * 40) + q + ("后" * 40)
    rows = [make_interaction(summary=summary)]
    seed_interactions(session_factory, rows)

    snippet = _get(client, company_id=DEFAULT_COMPANY, q=q).json()["items"][0]["snippet"]
    # 前后各 30 个 Unicode 字符
    assert snippet.count("前") == 30
    assert snippet.count("后") == 30
    assert "<em>命中的词</em>" in snippet


def test_q_literal_percent_and_underscore(client, session_factory):
    rows = [
        make_interaction(summary="进度 100% 完成"),
        make_interaction(summary="普通纪要"),
    ]
    seed_interactions(session_factory, rows)

    body = _get(client, company_id=DEFAULT_COMPANY, q="0%").json()
    assert [item["id"] for item in body["items"]] == [rows[0].id]
    assert "<em>0%</em>" in body["items"][0]["snippet"]


# ---------------------------------------------------------------------------
# 全部筛选 + org 隔离 + 软删 / 合并排除 + 坏游标 + q 校验
# ---------------------------------------------------------------------------
def test_all_filters(client, session_factory):
    due_before = datetime(2026, 2, 1, tzinfo=UTC)
    rows = [
        make_interaction(
            company_id="c1",
            contact_id="ct1",
            contact_name="甲",
            type="call",
            owner_user_id="u1",
            lead_id="l1",
            opportunity_id="o1",
            next_action="回访",
            next_action_due=datetime(2026, 1, 15, tzinfo=UTC),
            source="phone",
            summary="有 next_action",
        ),
        make_interaction(
            company_id="c1",
            contact_id="ct2",
            contact_name="乙",
            type="meeting",
            owner_user_id="u2",
            lead_id="l2",
            opportunity_id="o2",
            next_action=None,
            summary="无 next_action",
        ),
        make_interaction(
            company_id="c2",
            type="email",
            owner_user_id="u1",
            summary="其它公司",
        ),
    ]
    seed_interactions(session_factory, rows)

    assert {i["id"] for i in _get(client, company_id="c1").json()["items"]} == {
        rows[0].id, rows[1].id
    }
    assert {i["id"] for i in _get(client, contact_id="ct2").json()["items"]} == {
        rows[1].id
    }
    assert {i["id"] for i in _get(client, lead_id="l1").json()["items"]} == {
        rows[0].id
    }
    assert {i["id"] for i in _get(client, opportunity_id="o1").json()["items"]} == {
        rows[0].id
    }

    # 非对象 id 的筛选需要时间范围（否则 422 CRM_RANGE_REQUIRED），
    # 用一个覆盖全部记录的范围。
    rng = {
        "occurred_from": "2026-01-01T00:00:00+00:00",
        "occurred_to": "2027-01-01T00:00:00+00:00",
    }
    assert {i["id"] for i in _get(client, type="call", **rng).json()["items"]} == {
        rows[0].id
    }
    # type 多值
    assert {
        i["id"]
        for i in _get(client, type=["call", "email"], **rng).json()["items"]
    } == {rows[0].id, rows[2].id}
    assert {i["id"] for i in _get(client, owner_user_id="u1", **rng).json()["items"]} == {
        rows[0].id, rows[2].id
    }
    assert {i["id"] for i in _get(client, has_next_action="true", **rng).json()["items"]} == {
        rows[0].id
    }
    assert {
        i["id"]
        for i in _get(client, next_action_due_before=due_before.isoformat(), **rng).json()["items"]
    } == {rows[0].id}


def test_owner_me_resolves_to_current_user(client, session_factory):
    rows = [
        make_interaction(owner_user_id=DEFAULT_USER, summary="我负责的"),
        make_interaction(owner_user_id="someone-else", summary="别人负责的"),
    ]
    seed_interactions(session_factory, rows)
    body = _get(client, owner_user_id="me", company_id=DEFAULT_COMPANY).json()
    assert [item["id"] for item in body["items"]] == [rows[0].id]


def test_org_isolation(client, session_factory):
    foreign = make_interaction(org_id="other-org", summary="别的组织")
    seed_interactions(session_factory, [foreign])
    assert _get(client, company_id=DEFAULT_COMPANY).json()["items"] == []


def test_soft_deleted_and_merged_are_excluded(client, session_factory):
    rows = [
        make_interaction(summary="正常"),
        make_interaction(summary="已软删", deleted_at=datetime(2026, 1, 1, tzinfo=UTC)),
        make_interaction(summary="已合并", merged_into_id="survivor-id"),
    ]
    seed_interactions(session_factory, rows)
    got = [i["id"] for i in _get(client, company_id=DEFAULT_COMPANY).json()["items"]]
    assert got == [rows[0].id]


def test_bad_cursor_returns_422(client):
    resp = _get(client, company_id=DEFAULT_COMPANY, cursor="!!!not-base64!!!")
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "CRM_CURSOR_INVALID"


def test_q_length_validation(client):
    assert _get(client, company_id=DEFAULT_COMPANY, q="a").status_code == 422
    resp = _get(client, company_id=DEFAULT_COMPANY, q="a")
    assert resp.json()["error"]["code"] == "CRM_Q_INVALID"
    assert _get(client, company_id=DEFAULT_COMPANY, q="ab").status_code == 200


def test_summary_preview_truncated_to_120_chars(client, session_factory):
    rows = [make_interaction(summary="字" * 300)]
    seed_interactions(session_factory, rows)
    item = _get(client, company_id=DEFAULT_COMPANY).json()["items"][0]
    assert len(item["summary_preview"]) == 120
    assert item["summary_preview"] == "字" * 120


def test_item_fields_present(client, session_factory):
    rows = [
        make_interaction(
            contact_id="ct1",
            contact_name="甲",
            type="call",
            duration_minutes=45,
            next_action="回访",
            next_action_due=datetime(2026, 1, 15, tzinfo=UTC),
            source="phone",
        )
    ]
    seed_interactions(session_factory, rows)
    item = _get(client, company_id=DEFAULT_COMPANY).json()["items"][0]
    assert set(item.keys()) == {
        "id", "company_id", "contact_id", "contact_name", "type",
        "occurred_at", "duration_minutes", "summary_preview",
        "next_action", "next_action_due", "owner_user_id", "source",
    }
    assert item["contact_name"] == "甲"
    assert item["type"] == "call"
    assert item["duration_minutes"] == 45
    assert item["next_action"] == "回访"
    assert item["owner_user_id"] == DEFAULT_USER
    assert item["source"] == "phone"


def test_contacts_placeholder_table_is_migrated(client, session_factory):
    """联系人占位表由迁移链建出（同构本地占位）。"""
    contact = make_contact(name="虚构联系人")
    with session_factory() as session:
        session.add(contact)
        session.commit()
    assert _get(client, company_id=DEFAULT_COMPANY).status_code == 200


# ---------------------------------------------------------------------------
# 游标工具单元测试
# ---------------------------------------------------------------------------
def test_cursor_round_trip():
    c = encode_cursor(datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC), "00000000-0000-0000-0000-000000000001")
    assert "=" not in c, "base64url 应无填充"
    decoded = decode_cursor(c)
    assert decoded.occurred_at == datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)
    assert decoded.id == "00000000-0000-0000-0000-000000000001"


def test_cursor_rejects_bad_input():
    for bad in ["", "!!!!", "e30=", "{}", "eyJ0IjoxLCJpZCI6IjEifQ=="]:
        with pytest.raises(CursorError):
            decode_cursor(bad)


def test_cursor_rejects_non_uuid_id():
    token = encode_cursor(datetime(2026, 1, 1, tzinfo=UTC), "not-a-uuid")
    with pytest.raises(CursorError):
        decode_cursor(token)



# ---------------------------------------------------------------------------
# 响应契约：只有 {items, next_cursor}，不返回 total（任务书明确要求）
# ---------------------------------------------------------------------------
def test_response_has_no_total(client, session_factory):
    seed_interactions(session_factory, [make_interaction()])
    body = _get(client, company_id=DEFAULT_COMPANY).json()
    assert set(body.keys()) == {"items", "next_cursor"}, f"响应多了字段：{set(body.keys())}"
    assert "total" not in body, "任务书明确要求「不返回 total」"


# ---------------------------------------------------------------------------
# limit：默认 20、最大 50（51 ⇒ 422）
# ---------------------------------------------------------------------------
def test_limit_default_20_and_cap_50(client, session_factory):
    seed_interactions(
        session_factory,
        [
            make_interaction(
                occurred_at=BASE + timedelta(minutes=i),
                summary=f"第 {i} 条",
            )
            for i in range(25)
        ],
    )
    # 不传 limit ⇒ 默认 20 条，且有下一页游标（说明还有数据）
    body = _get(client, company_id=DEFAULT_COMPANY).json()
    assert len(body["items"]) == 20, f"默认 limit 应为 20，实际 {len(body['items'])}"
    assert body["next_cursor"] is not None
    # limit=51 ⇒ 超出上限 ⇒ 422
    assert _get(client, company_id=DEFAULT_COMPANY, limit=51).status_code == 422
