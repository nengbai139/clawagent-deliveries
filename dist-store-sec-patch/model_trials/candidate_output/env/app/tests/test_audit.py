from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

import audit
from models import AuditLog


def test_resolve_request_id_accepts_valid_header():
    value = "req-abc_123.4:5"
    assert audit.resolve_request_id(value) == value


def test_resolve_request_id_generates_uuid_for_invalid_header():
    generated = audit.resolve_request_id("bad id with spaces")
    uuid.UUID(generated)
    assert audit.resolve_request_id(None) != audit.resolve_request_id(None)
    assert audit.resolve_request_id("a" * 129) != "a" * 129


def test_write_audit_persists_row(session):
    record = audit.write_audit(
        session,
        request_id="req-1",
        user_id="u-alice",
        action="patch.apply",
        result="success",
        detail="{}",
    )
    session.commit()
    assert record.id and record.created_at
    stored = session.execute(
        select(AuditLog).where(AuditLog.request_id == "req-1")
    ).scalar_one()
    assert stored.user_id == "u-alice"
    assert stored.result == "success"


@pytest.mark.parametrize("missing", ["request_id", "user_id", "action", "result"])
def test_write_audit_rejects_missing_fields(session, missing):
    kwargs = {
        "request_id": "req-2",
        "user_id": "u-alice",
        "action": "patch.apply",
        "result": "denied",
    }
    kwargs[missing] = ""
    with pytest.raises(ValueError):
        audit.write_audit(session, **kwargs)


def test_write_audit_rejects_illegal_result(session):
    with pytest.raises(ValueError):
        audit.write_audit(
            session,
            request_id="req-3",
            user_id="u-alice",
            action="patch.apply",
            result="maybe",
        )
