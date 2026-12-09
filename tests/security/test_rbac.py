"""验收标准 6：越权访问其他城市 / 站点的数据被拒，每个角色都有用例。"""

from __future__ import annotations

import pytest

from app.security.models import Candidate, Station
from app.security.rbac import (
    ROLE_ADMIN,
    ROLE_AUDITOR,
    ROLE_OPERATIONS,
    ROLE_RECRUITER,
    ROLE_STATION_MANAGER,
    Actor,
)


@pytest.fixture()
def seeded(client, session_factory):
    with session_factory() as session:
        session.add_all([
            Station(org_id="org-001", name="北京望京站", city="北京", id="st-bj-1"),
            Station(org_id="org-001", name="北京中关村站", city="北京", id="st-bj-2"),
            Station(org_id="org-001", name="上海陆家嘴站", city="上海", id="st-sh-1"),
            Candidate(org_id="org-001", station_id="st-bj-1", status="new", id="c-bj-1", name_token=None),
            Candidate(org_id="org-001", station_id="st-bj-2", status="new", id="c-bj-2", name_token=None),
            Candidate(org_id="org-001", station_id="st-sh-1", status="new", id="c-sh-1", name_token=None),
        ])
        session.commit()
    return client


@pytest.mark.parametrize(
    "role,scope_city,station_ids",
    [
        (ROLE_RECRUITER, "北京", ("st-bj-1",)),
        (ROLE_STATION_MANAGER, "北京", ("st-bj-1",)),
        (ROLE_OPERATIONS, "北京", ()),
        (ROLE_AUDITOR, "北京", ()),
    ],
)
def test_cross_city_access_denied_for_every_role(seeded, role, scope_city, station_ids):
    client = seeded
    client.app.state.current_actor = Actor(role=role, actor_id=f"{role}-1", scope_city=scope_city, scope_station_ids=station_ids)

    r = client.get("/api/v1/candidates/c-sh-1")
    assert r.status_code == 404, f"{role} 越权访问上海候选人应被拒：{r.status_code} {r.text}"
    assert r.json()["code"] == "CANDIDATE_NOT_FOUND"


def test_admin_can_access_cross_city(seeded):
    client = seeded
    client.app.state.current_actor = Actor(role=ROLE_ADMIN, actor_id="admin-1")
    r = client.get("/api/v1/candidates/c-sh-1")
    assert r.status_code == 200, r.text


@pytest.mark.parametrize("role", [ROLE_RECRUITER, ROLE_STATION_MANAGER])
def test_cross_station_same_city_denied(seeded, role):
    client = seeded
    client.app.state.current_actor = Actor(role=role, actor_id=f"{role}-1", scope_city="北京", scope_station_ids=("st-bj-1",))
    r = client.get("/api/v1/candidates/c-bj-2")
    assert r.status_code == 404, r.text


def test_in_scope_access_allowed(seeded):
    client = seeded
    client.app.state.current_actor = Actor(role=ROLE_RECRUITER, actor_id="recruiter-1", scope_city="北京", scope_station_ids=("st-bj-1",))
    r = client.get("/api/v1/candidates/c-bj-1")
    assert r.status_code == 200, r.text
    assert r.json()["id"] == "c-bj-1"


def test_export_requires_approval(seeded):
    client = seeded
    # 在范围内但未审批导出 ⇒ 403
    client.app.state.current_actor = Actor(role=ROLE_RECRUITER, actor_id="recruiter-1", scope_city="北京", scope_station_ids=("st-bj-1",))
    r = client.post("/api/v1/candidates/c-bj-1/export")
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "export_not_approved"

    # 审批通过 ⇒ 200
    client.app.state.current_actor = Actor(
        role=ROLE_RECRUITER, actor_id="recruiter-1", scope_city="北京",
        scope_station_ids=("st-bj-1",), export_approved=True,
    )
    r = client.post("/api/v1/candidates/c-bj-1/export")
    assert r.status_code == 200, r.text
