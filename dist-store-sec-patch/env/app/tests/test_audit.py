"""Audit-trail tests: all write attempts must leave four-field audit rows."""

from __future__ import annotations

import re

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from audit import ALLOWED_RESULTS, REQUEST_ID_RE, resolve_request_id, write_audit
from models import AuditLog, PatchRecord, User
from support import (
    TOKEN_ADMIN,
    TOKEN_OPERATOR,
    TOKEN_VIEWER,
    auth,
    valid_payload,
)

MANDATORY_FIELDS = ("request_id", "user_id", "action", "result")


def _audit_rows(engine, request_id: str) -> list[AuditLog]:
    with Session(engine) as session:
        return list(
            session.scalars(
                select(AuditLog).where(AuditLog.request_id == request_id)
            ).all()
        )


def _assert_four_fields(row: AuditLog) -> None:
    for field_name in MANDATORY_FIELDS:
        value = getattr(row, field_name)
        assert isinstance(value, str) and value.strip() != "", field_name


def test_success_writes_audit_with_four_fields(client, engine) -> None:
    request_id = "req-audit-success-001"
    response = client.post(
        "/api/storage/patches",
        json=valid_payload(),
        headers={**auth(TOKEN_OPERATOR), "X-Request-Id": request_id},
    )
    assert response.status_code == 201
    assert response.headers["X-Request-Id"] == request_id
    rows = _audit_rows(engine, request_id)
    assert len(rows) == 1
    row = rows[0]
    _assert_four_fields(row)
    assert row.user_id == "u-bob"
    assert row.action == "patch.apply"
    assert row.result == "success"


def test_denied_request_writes_audit_with_anonymous_user(client, engine) -> None:
    request_id = "req-audit-denied-anon"
    response = client.post(
        "/api/storage/patches",
        json=valid_payload(),
        headers={"X-Request-Id": request_id},
    )
    assert response.status_code == 401
    rows = _audit_rows(engine, request_id)
    assert len(rows) == 1
    _assert_four_fields(rows[0])
    assert rows[0].user_id == "anonymous"
    assert rows[0].result == "denied"


def test_scope_denied_request_writes_audit(client, engine) -> None:
    request_id = "req-audit-denied-scope"
    response = client.post(
        "/api/storage/patches",
        json=valid_payload(),
        headers={**auth(TOKEN_VIEWER), "X-Request-Id": request_id},
    )
    assert response.status_code == 403
    rows = _audit_rows(engine, request_id)
    assert len(rows) == 1
    assert rows[0].user_id == "u-carol"
    assert rows[0].result == "denied"


def test_rejected_request_writes_audit(client, engine) -> None:
    request_id = "req-audit-rejected-001"
    response = client.post(
        "/api/storage/patches",
        json=valid_payload(package_name="../etc/passwd"),
        headers={**auth(TOKEN_OPERATOR), "X-Request-Id": request_id},
    )
    assert response.status_code == 400
    rows = _audit_rows(engine, request_id)
    assert len(rows) == 1
    _assert_four_fields(rows[0])
    assert rows[0].user_id == "u-bob"
    assert rows[0].result == "rejected"


def test_every_write_attempt_produces_an_audit_row(client, engine) -> None:
    with Session(engine) as session:
        before = int(session.scalar(select(func.count()).select_from(AuditLog)) or 0)
    client.post(
        "/api/storage/patches",
        json=valid_payload(),
        headers={**auth(TOKEN_OPERATOR), "X-Request-Id": "req-count-1"},
    )
    client.post(
        "/api/storage/patches",
        json=valid_payload(),
        headers={**auth(TOKEN_VIEWER), "X-Request-Id": "req-count-2"},
    )
    client.post(
        "/api/storage/patches",
        json={},
        headers={**auth(TOKEN_OPERATOR), "X-Request-Id": "req-count-3"},
    )
    with Session(engine) as session:
        after = int(session.scalar(select(func.count()).select_from(AuditLog)) or 0)
    assert after - before == 3


def test_request_id_is_echoed_and_stored(client, engine) -> None:
    request_id = "trace-abc_123:xyz.456"
    response = client.post(
        "/api/storage/patches",
        json=valid_payload(),
        headers={**auth(TOKEN_OPERATOR), "X-Request-Id": request_id},
    )
    assert response.status_code == 201
    assert response.json()["request_id"] == request_id
    assert len(_audit_rows(engine, request_id)) == 1


def test_unsafe_request_id_is_replaced(client, engine) -> None:
    unsafe = "bad id with spaces!!"
    response = client.post(
        "/api/storage/patches",
        json=valid_payload(),
        headers={**auth(TOKEN_OPERATOR), "X-Request-Id": unsafe},
    )
    assert response.status_code == 201
    generated = response.json()["request_id"]
    assert generated != unsafe
    assert REQUEST_ID_RE.fullmatch(generated)
    assert len(_audit_rows(engine, generated)) == 1


def test_resolve_request_id_rejects_overlong_value() -> None:
    generated = resolve_request_id("a" * 500)
    assert REQUEST_ID_RE.fullmatch(generated)
    assert len(generated) <= 128


def test_audit_endpoint_requires_audit_scope(client) -> None:
    no_token = client.get("/api/storage/audit")
    assert no_token.status_code == 401
    operator = client.get("/api/storage/audit", headers=auth(TOKEN_OPERATOR))
    assert operator.status_code == 403
    admin = client.get("/api/storage/audit", headers=auth(TOKEN_ADMIN))
    assert admin.status_code == 200
    assert isinstance(admin.json()["audit"], list)


def test_audit_endpoint_filters_by_request_id(client) -> None:
    request_id = "req-audit-filter-001"
    client.post(
        "/api/storage/patches",
        json=valid_payload(),
        headers={**auth(TOKEN_OPERATOR), "X-Request-Id": request_id},
    )
    response = client.get(
        f"/api/storage/audit?request_id={request_id}",
        headers=auth(TOKEN_ADMIN),
    )
    assert response.status_code == 200
    rows = response.json()["audit"]
    assert len(rows) == 1
    assert rows[0]["request_id"] == request_id
    assert set(MANDATORY_FIELDS).issubset(rows[0].keys())


def test_write_audit_validates_mandatory_fields(engine) -> None:
    with Session(engine) as session:
        with pytest.raises(ValueError):
            write_audit(
                session,
                request_id="",
                user_id="u-bob",
                action="patch.apply",
                result="success",
            )
        with pytest.raises(ValueError):
            write_audit(
                session,
                request_id="req-x",
                user_id="",
                action="patch.apply",
                result="success",
            )
        with pytest.raises(ValueError):
            write_audit(
                session,
                request_id="req-x",
                user_id="u-bob",
                action="patch.apply",
                result="unknown",
            )
    assert "success" in ALLOWED_RESULTS


def test_denied_request_creates_no_patch_record(client, engine) -> None:
    with Session(engine) as session:
        before = int(session.scalar(select(func.count()).select_from(PatchRecord)) or 0)
    response = client.post(
        "/api/storage/patches",
        json=valid_payload(nodes=["node-3"]),
        headers={**auth(TOKEN_OPERATOR), "X-Request-Id": "req-no-write-001"},
    )
    assert response.status_code == 403
    with Session(engine) as session:
        after = int(session.scalar(select(func.count()).select_from(PatchRecord)) or 0)
    assert after == before
    assert len(_audit_rows(engine, "req-no-write-001")) == 1


def test_seed_audit_row_is_present(engine) -> None:
    with Session(engine) as session:
        row = session.scalar(
            select(AuditLog).where(AuditLog.request_id == "seed-bootstrap")
        )
        assert row is not None
        assert row.user_id == "u-alice"
        assert session.scalar(select(func.count()).select_from(User)) == 4
