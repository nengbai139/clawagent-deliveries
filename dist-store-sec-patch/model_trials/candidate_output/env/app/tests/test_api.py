from __future__ import annotations

import json

from sqlalchemy import func, select

from models import AuditLog, PatchRecord

VALID_CHECKSUM = "c" * 64


def _valid_payload(**overrides):
    payload = {
        "patch_version": "v2.0.1",
        "package_name": "storage-agent",
        "checksum_sha256": VALID_CHECKSUM,
        "nodes": ["node-1", "node-2"],
        "notes": "routine security update",
    }
    payload.update(overrides)
    return payload


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def _count(session_factory, model):
    with session_factory() as session:
        return session.execute(select(func.count()).select_from(model)).scalar_one()


def test_healthz(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_apply_patch_success(client, session_factory):
    response = client.post(
        "/api/storage/patches",
        headers={**_auth("tok-alice-admin"), "X-Request-Id": "req-success-1"},
        content=json.dumps(_valid_payload()),
    )
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "applied"
    assert body["request_id"] == "req-success-1"
    assert response.headers["X-Request-Id"] == "req-success-1"
    assert body["nodes"] == ["node-1", "node-2"]
    assert len(body["patch_ids"]) == 2
    assert body["audit_id"]
    assert _count(session_factory, PatchRecord) == 3
    with session_factory() as session:
        audit_row = session.execute(
            select(AuditLog).where(AuditLog.request_id == "req-success-1")
        ).scalar_one()
        assert audit_row.result == "success"
        assert audit_row.user_id == "u-alice"


def test_x_api_key_header_accepted(client):
    response = client.post(
        "/api/storage/patches",
        headers={"X-API-Key": "tok-alice-admin"},
        content=json.dumps(_valid_payload()),
    )
    assert response.status_code == 201


def test_unauthorized_is_audited_and_writes_nothing(client, session_factory):
    before = _count(session_factory, PatchRecord)
    response = client.post(
        "/api/storage/patches",
        headers={"X-Request-Id": "req-noauth"},
        content=json.dumps(_valid_payload()),
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "unauthorized"
    assert response.headers["X-Request-Id"] == "req-noauth"
    assert _count(session_factory, PatchRecord) == before
    with session_factory() as session:
        row = session.execute(
            select(AuditLog).where(AuditLog.request_id == "req-noauth")
        ).scalar_one()
        assert row.user_id == "anonymous"
        assert row.result == "denied"
        assert row.action == "patch.apply"


def test_disabled_user_denied(client, session_factory):
    response = client.post(
        "/api/storage/patches",
        headers=_auth("tok-dave-disabled"),
        content=json.dumps(_valid_payload(nodes=["node-3"])),
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "user_disabled"
    assert _count(session_factory, PatchRecord) == 1


def test_viewer_missing_scope_denied(client, session_factory):
    response = client.post(
        "/api/storage/patches",
        headers=_auth("tok-carol-viewer"),
        content=json.dumps(_valid_payload()),
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "missing_scope"
    assert _count(session_factory, PatchRecord) == 1


def test_multi_node_partial_unauthorized_rejects_whole_request(client, session_factory):
    response = client.post(
        "/api/storage/patches",
        headers=_auth("tok-bob-operator"),
        content=json.dumps(_valid_payload(nodes=["node-1", "node-3"])),
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "node_not_allowed"
    assert _count(session_factory, PatchRecord) == 1


def test_validation_failure_audited_as_rejected(client, session_factory):
    response = client.post(
        "/api/storage/patches",
        headers=_auth("tok-alice-admin"),
        content=json.dumps(_valid_payload(unknown="x")),
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "unknown_field"
    with session_factory() as session:
        row = session.execute(
            select(AuditLog).where(AuditLog.user_id == "u-alice")
        ).scalars().all()[-1]
        assert row.result == "rejected"


def test_body_too_large_returns_413_and_audits(client, session_factory):
    raw = json.dumps(_valid_payload(notes="a" * 5000))
    response = client.post(
        "/api/storage/patches",
        headers=_auth("tok-alice-admin"),
        content=raw,
    )
    assert response.status_code == 413
    assert response.json()["detail"] == "body_too_large"
    assert _count(session_factory, AuditLog) == 2


def test_unknown_node_returns_404_without_patch_records(client, session_factory):
    response = client.post(
        "/api/storage/patches",
        headers=_auth("tok-alice-admin"),
        content=json.dumps(_valid_payload(nodes=["node-1", "node-999"])),
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "node_not_found"
    assert _count(session_factory, PatchRecord) == 1


def test_nodes_endpoint_requires_patch_read(client):
    assert client.get("/api/storage/nodes").status_code == 401
    disabled = client.get("/api/storage/nodes", headers=_auth("tok-dave-disabled"))
    assert disabled.status_code == 403
    assert disabled.json()["detail"] == "user_disabled"
    ok = client.get("/api/storage/nodes", headers=_auth("tok-carol-viewer"))
    assert ok.status_code == 200
    keys = [node["node_key"] for node in ok.json()["nodes"]]
    assert keys == ["node-1", "node-2", "node-3"]


def test_audit_endpoint_requires_audit_read(client):
    assert client.get("/api/storage/audit").status_code == 401
    denied = client.get("/api/storage/audit", headers=_auth("tok-bob-operator"))
    assert denied.status_code == 403
    assert denied.json()["detail"] == "missing_scope"
    ok = client.get(
        "/api/storage/audit",
        params={"request_id": "seed-bootstrap"},
        headers=_auth("tok-alice-admin"),
    )
    assert ok.status_code == 200
    logs = ok.json()["logs"]
    assert len(logs) == 1
    assert logs[0]["user_id"] == "u-alice"
