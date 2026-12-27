"""Validation and injection-boundary tests (minimum/maximum/empty/overlong)."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from models import AuditLog, PatchRecord, StorageNode, User
from patch_validator import decode_patch_body, validate_patch_payload
from support import TOKEN_ADMIN, TOKEN_OPERATOR, auth, valid_payload


def _post(client, payload, *, token: str = TOKEN_OPERATOR, headers_extra=None):
    headers = auth(token)
    if headers_extra:
        headers.update(headers_extra)
    return client.post("/api/storage/patches", json=payload, headers=headers)


def test_minimum_valid_payload_is_accepted(client) -> None:
    minimal = {
        "patch_version": "1.0.0",
        "package_name": "a",
        "checksum_sha256": "0" * 64,
        "nodes": ["node-1"],
    }
    response = _post(client, minimal)
    assert response.status_code == 201
    assert response.json()["nodes"] == ["node-1"]


def test_maximum_valid_payload_is_accepted(client) -> None:
    maximal = valid_payload(notes="n" * 500)
    response = _post(client, maximal)
    assert response.status_code == 201


def test_validator_accepts_maximum_node_count() -> None:
    nodes = [f"node-{index}" for index in range(1, 17)]
    result = validate_patch_payload(valid_payload(nodes=nodes), max_nodes_per_patch=16)
    assert result.ok is True
    assert result.cleaned is not None
    assert len(result.cleaned["nodes"]) == 16


def test_validator_rejects_too_many_nodes() -> None:
    nodes = [f"node-{index}" for index in range(1, 18)]
    result = validate_patch_payload(valid_payload(nodes=nodes), max_nodes_per_patch=16)
    assert result.ok is False
    assert "too_many" in result.error_codes()


def test_empty_payload_is_rejected(client) -> None:
    response = _post(client, {})
    assert response.status_code == 400
    body = response.json()
    assert body["error"] == "validation_error"
    assert "empty_payload" in {issue["code"] for issue in body["issues"]}


def test_empty_body_is_rejected(client) -> None:
    response = client.post(
        "/api/storage/patches",
        content=b"",
        headers={**auth(TOKEN_OPERATOR), "Content-Type": "application/json"},
    )
    assert response.status_code == 400
    assert response.json()["error"] == "empty_body"


def test_empty_required_fields_are_rejected(client) -> None:
    response = _post(
        client,
        valid_payload(patch_version="", package_name="", checksum_sha256="", nodes=[]),
    )
    assert response.status_code == 400
    codes = {issue["code"] for issue in response.json()["issues"]}
    assert {"empty", "empty", "empty", "empty"} == codes or codes >= {"empty"}


def test_overlong_notes_are_rejected(client) -> None:
    response = _post(client, valid_payload(notes="x" * 501))
    assert response.status_code == 400
    codes = {issue["code"] for issue in response.json()["issues"]}
    assert "too_long" in codes


def test_overlong_package_name_is_rejected(client) -> None:
    response = _post(client, valid_payload(package_name="a" * 65))
    assert response.status_code == 400
    codes = {issue["code"] for issue in response.json()["issues"]}
    assert "too_long" in codes


def test_overlong_patch_version_is_rejected(client) -> None:
    response = _post(client, valid_payload(patch_version="1.2.3-" + "a" * 70))
    assert response.status_code == 400
    codes = {issue["code"] for issue in response.json()["issues"]}
    assert "too_long" in codes


def test_overlong_body_returns_413(client) -> None:
    response = _post(client, valid_payload(notes="x" * 5000))
    assert response.status_code == 413
    assert response.json()["error"] == "body_too_large"


def test_invalid_json_is_rejected(client) -> None:
    response = client.post(
        "/api/storage/patches",
        content=b"{not json!",
        headers={**auth(TOKEN_OPERATOR), "Content-Type": "application/json"},
    )
    assert response.status_code == 400
    assert response.json()["error"] == "invalid_json"


def test_invalid_checksum_format_is_rejected(client) -> None:
    response = _post(client, valid_payload(checksum_sha256="A" * 64))
    assert response.status_code == 400
    assert "invalid_format" in {issue["code"] for issue in response.json()["issues"]}


def test_invalid_patch_version_format_is_rejected(client) -> None:
    response = _post(client, valid_payload(patch_version="latest"))
    assert response.status_code == 400
    assert "invalid_format" in {issue["code"] for issue in response.json()["issues"]}


def test_unknown_field_is_rejected(client) -> None:
    response = _post(client, valid_payload(role="admin", extra="x"))
    assert response.status_code == 400
    codes = {issue["code"] for issue in response.json()["issues"]}
    assert "unknown_field" in codes


def test_duplicate_nodes_are_rejected(client) -> None:
    response = _post(client, valid_payload(nodes=["node-1", "node-1"]))
    assert response.status_code == 400
    assert "duplicate" in {issue["code"] for issue in response.json()["issues"]}


def test_sql_injection_in_package_is_rejected_and_tables_intact(client, engine) -> None:
    payload = valid_payload(package_name="storage-agent'; DROP TABLE audit_logs;--")
    response = _post(client, payload, token=TOKEN_ADMIN)
    assert response.status_code == 400
    assert response.json()["error"] == "validation_error"
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(AuditLog)) >= 1
        assert session.scalar(select(func.count()).select_from(User)) == 4
        assert session.scalar(select(func.count()).select_from(StorageNode)) == 3


def test_sql_injection_in_notes_is_rejected(client) -> None:
    payload = valid_payload(notes="x' OR '1'='1")
    response = _post(client, payload)
    assert response.status_code == 400
    codes = {issue["code"] for issue in response.json()["issues"]}
    assert any(code.startswith("injection_") for code in codes)


def test_sql_comment_in_notes_is_rejected(client) -> None:
    response = _post(client, valid_payload(notes="normal--comment"))
    assert response.status_code == 400
    assert any(
        issue["code"].startswith("injection_")
        for issue in response.json()["issues"]
    )


def test_shell_injection_in_notes_is_rejected(client) -> None:
    response = _post(client, valid_payload(notes="$(id) && rm -rf /"))
    assert response.status_code == 400
    assert any(
        issue["code"].startswith("injection_")
        for issue in response.json()["issues"]
    )


def test_newline_in_notes_is_rejected(client) -> None:
    response = _post(client, valid_payload(notes="line1\nline2"))
    assert response.status_code == 400
    assert "injection_control_char" in {
        issue["code"] for issue in response.json()["issues"]
    }


def test_path_traversal_package_is_rejected(client) -> None:
    response = _post(client, valid_payload(package_name="../etc/passwd"))
    assert response.status_code == 400
    assert "invalid_format" in {issue["code"] for issue in response.json()["issues"]}


def test_node_key_injection_is_rejected(client) -> None:
    response = _post(client, valid_payload(nodes=["node-1;DROP"]))
    assert response.status_code == 400
    assert "invalid_format" in {issue["code"] for issue in response.json()["issues"]}


def test_rejected_request_does_not_create_patch_record(client, engine) -> None:
    with Session(engine) as session:
        before = session.scalar(select(func.count()).select_from(PatchRecord))
    response = _post(client, valid_payload(package_name="../evil"))
    assert response.status_code == 400
    with Session(engine) as session:
        after = session.scalar(select(func.count()).select_from(PatchRecord))
    assert after == before


def test_decode_patch_body_boundaries() -> None:
    failure, payload = decode_patch_body(b'{"a":1}', max_body_bytes=16)
    assert failure is None and payload == {"a": 1}
    failure, payload = decode_patch_body(b"x" * 17, max_body_bytes=16)
    assert failure is not None and failure.error_codes() == ("body_too_large",)
    assert payload is None
    failure, payload = decode_patch_body(b"", max_body_bytes=16)
    assert failure is not None and failure.error_codes() == ("empty_body",)
    assert payload is None
