"""mock 服务契约测试（pytest + FastAPI TestClient）。"""

from __future__ import annotations

from fastapi.testclient import TestClient

import app as mock_app

client = TestClient(mock_app.app)


def _fresh_session() -> str:
    r = client.post("/api/v1/agent/sessions", json={"source_channel": "poster_001"})
    assert r.status_code == 200
    return r.json()["session_id"]


def test_health() -> None:
    assert client.get("/api/v1/health").json() == {"status": "ok"}


def test_consent_records_version_and_time() -> None:
    r = client.post(
        "/api/v1/consents",
        json={"version": "v1.0", "at": "2026-12-21T00:00:00Z", "source_channel": "poster_001"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["version"] == "v1.0"
    assert body["at"] == "2026-12-21T00:00:00Z"
    assert body["source_channel"] == "poster_001"


def test_seven_fields_flow_reaches_station_card() -> None:
    sid = _fresh_session()
    steps = ["张三", "13800138000", "1998-05", "朝阳区望京街道", "全职", "是", "随时"]
    last = None
    for i, text in enumerate(steps, start=1):
        r = client.post(f"/api/v1/agent/sessions/{sid}/messages", json={"text": text})
        assert r.status_code == 200
        last = r.json()
        assert last["progress"]["done"] == i
    assert last is not None
    assert last["progress"]["total"] == 7
    assert "show_stations" in last["actions"]
    assert last["card"]["type"] == "station_list"
    assert len(last["card"]["stations"]) >= 1


def test_policy_answer_card_has_citation_and_disclaimer() -> None:
    sid = _fresh_session()
    r = client.post(f"/api/v1/agent/sessions/{sid}/messages", json={"text": "保险怎么算"})
    card = r.json()["card"]
    assert card["type"] == "policy_answer"
    assert card["citation"]["title"]
    assert card["disclaimer"]


def test_minor_ends_flow() -> None:
    sid = _fresh_session()
    client.post(f"/api/v1/agent/sessions/{sid}/messages", json={"text": "张三"})
    client.post(f"/api/v1/agent/sessions/{sid}/messages", json={"text": "13800138000"})
    r = client.post(f"/api/v1/agent/sessions/{sid}/messages", json={"text": "2012-01"})
    assert "end_minor" in r.json()["actions"]


def test_booking_create_reschedule_cancel() -> None:
    sid = _fresh_session()
    for text in ["张三", "13800138000", "1998-05", "朝阳区望京街道", "全职", "是", "随时"]:
        client.post(f"/api/v1/agent/sessions/{sid}/messages", json={"text": text})
    me = client.get(f"/api/v1/me?session_id={sid}").json()
    cid = me["candidate"]["id"]
    r = client.post(
        "/api/v1/bookings",
        json={"candidate_id": cid, "station_id": "st-001", "slot_start": "2026-12-22T09:00:00+08:00"},
    )
    bid = r.json()["id"]
    r2 = client.post(f"/api/v1/bookings/{bid}/reschedule", json={"slot_start": "2026-12-22T14:00:00+08:00"})
    assert r2.json()["slot_start"] == "2026-12-22T14:00:00+08:00"
    r3 = client.post(f"/api/v1/bookings/{bid}/cancel")
    assert r3.json()["status"] == "cancelled"


def test_me_view_patch_export_revoke() -> None:
    sid = _fresh_session()
    client.post(f"/api/v1/agent/sessions/{sid}/messages", json={"text": "张三"})
    me = client.get(f"/api/v1/me?session_id={sid}").json()
    assert me["candidate"]["name_token"].startswith("tok_name_")

    p = client.patch(f"/api/v1/me?session_id={sid}", json={"field": "birth_ym", "value": "1997-06"})
    assert p.json()["candidate"]["birth_ym"] == "1997-06"

    exp = client.get(f"/api/v1/me/export?session_id={sid}").json()
    assert exp["candidate"]["birth_ym"] == "1997-06"

    rv = client.post(f"/api/v1/me/revoke?session_id={sid}").json()
    assert rv["revoked"] is True
    after = client.get(f"/api/v1/me?session_id={sid}").json()
    assert after["candidate"]["status"] == "revoked"


def test_events_outbox_emits_contract_events() -> None:
    kinds = [e["kind"] for e in client.get("/api/v1/events").json()["events"]]
    for expected in ["candidate.created", "candidate.completed", "booking.created", "booking.cancelled"]:
        assert expected in kinds
