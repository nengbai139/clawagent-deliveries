"""同意与权利请求：版本 / 时间 / 渠道；查看 / 更正 / 删除 / 副本下载的时限跟踪。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.security.consent import (
    create_rights_request,
    export_consent_history,
    list_expired_requests,
    record_consent,
)
from app.security.models import Candidate, ConsentRecord, RightsRequest

NOW = datetime(2026, 12, 9, 12, 0, 0, tzinfo=timezone.utc)


def _candidate(db_session) -> str:
    c = Candidate(org_id="org-001", status="new")
    db_session.add(c)
    db_session.commit()
    return c.id


def test_record_consent_sets_candidate_fields(db_session):
    cid = _candidate(db_session)
    rec = record_consent(
        db_session,
        candidate_id=cid,
        consent_version="v2.1",
        channel="qr",
        consent_at=NOW,
    )
    assert rec.consent_version == "v2.1"
    assert rec.consent_channel == "qr"
    candidate = db_session.get(Candidate, cid)
    assert candidate.consent_version == "v2.1"
    # SQLite 不存 tz ⇒ 与 NOW 按 naive UTC 比较
    assert candidate.consent_at == NOW.replace(tzinfo=None)


def test_create_rights_request_sets_due_at(db_session):
    cid = _candidate(db_session)
    req = create_rights_request(db_session, candidate_id=cid, request_type="copy", due_days=30, now=NOW)
    assert req.status == "pending"
    assert req.due_at == NOW + timedelta(days=30)


def test_expired_requests_are_marked(db_session):
    cid = _candidate(db_session)
    req = create_rights_request(db_session, candidate_id=cid, request_type="view", due_days=30, now=NOW)
    # 快进 31 天
    expired = list_expired_requests(db_session, now=NOW + timedelta(days=31))
    assert req.id in {r.id for r in expired}
    assert db_session.get(RightsRequest, req.id).status == "expired"


def test_consent_history_export(db_session):
    cid = _candidate(db_session)
    record_consent(db_session, candidate_id=cid, consent_version="v1", channel="qr", consent_at=NOW - timedelta(days=10))
    record_consent(db_session, candidate_id=cid, consent_version="v2", channel="h5", consent_at=NOW)
    history = export_consent_history(db_session, cid)
    assert [h["version"] for h in history] == ["v1", "v2"]
    assert [h["channel"] for h in history] == ["qr", "h5"]
