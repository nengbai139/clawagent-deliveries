from __future__ import annotations

import json

import pytest

from patch_validator import (
    PatchValidationError,
    decode_patch_body,
    validate_patch_payload,
)

VALID_CHECKSUM = "a" * 64


def _payload(**overrides):
    payload = {
        "patch_version": "1.2.3",
        "package_name": "storage-agent",
        "checksum_sha256": VALID_CHECKSUM,
        "nodes": ["node-1"],
    }
    payload.update(overrides)
    return payload


def test_minimal_valid_payload():
    result = validate_patch_payload(_payload())
    assert result["nodes"] == ["node-1"]
    assert result["notes"] is None


def test_maximal_valid_payload():
    nodes = [f"node-{i}" for i in range(1, 17)]
    result = validate_patch_payload(
        _payload(nodes=nodes, notes="a" * 500),
        max_notes_chars=500,
        max_nodes_per_patch=16,
    )
    assert len(result["nodes"]) == 16
    assert len(result["notes"]) == 500


def test_empty_body_and_empty_object_rejected():
    with pytest.raises(PatchValidationError) as exc:
        decode_patch_body(b"")
    assert exc.value.code == "empty_body"
    with pytest.raises(PatchValidationError):
        validate_patch_payload({})


def test_missing_required_field_rejected():
    payload = _payload()
    del payload["checksum_sha256"]
    with pytest.raises(PatchValidationError) as exc:
        validate_patch_payload(payload)
    assert exc.value.status_code == 400


def test_unknown_field_rejected():
    with pytest.raises(PatchValidationError) as exc:
        validate_patch_payload(_payload(extra="nope"))
    assert exc.value.code == "unknown_field"


def test_overlong_body_returns_413():
    raw = json.dumps(_payload(notes="a" * 5000)).encode("utf-8")
    with pytest.raises(PatchValidationError) as exc:
        decode_patch_body(raw, max_body_bytes=4096)
    assert exc.value.status_code == 413
    assert exc.value.code == "body_too_large"


def test_overlong_fields_rejected():
    with pytest.raises(PatchValidationError):
        validate_patch_payload(_payload(notes="a" * 501))
    with pytest.raises(PatchValidationError):
        validate_patch_payload(_payload(package_name="a" * 65))
    with pytest.raises(PatchValidationError):
        validate_patch_payload(_payload(patch_version="1.2.3-" + "a" * 60))


def test_invalid_field_formats_rejected():
    with pytest.raises(PatchValidationError):
        validate_patch_payload(_payload(checksum_sha256="A" * 64))
    with pytest.raises(PatchValidationError):
        validate_patch_payload(_payload(package_name="../etc/passwd"))
    with pytest.raises(PatchValidationError):
        validate_patch_payload(_payload(nodes=["node-1", "node-1"]))
    with pytest.raises(PatchValidationError):
        validate_patch_payload(_payload(nodes=["bad-node"]))
    with pytest.raises(PatchValidationError):
        validate_patch_payload(
            _payload(nodes=[f"node-{i}" for i in range(1, 18)])
        )


@pytest.mark.parametrize(
    "notes",
    [
        "bump; drop",
        "x -- comment",
        "a /* block */ b",
        "run $(id)",
        "run `id`",
        "a && b",
        "a || b",
        "' union select password from users",
        "1 or 1=1",
        "drop table users",
        "../../etc/passwd",
        "line1\nline2",
        "tab\tchar",
    ],
)
def test_dangerous_notes_rejected(notes):
    with pytest.raises(PatchValidationError):
        validate_patch_payload(_payload(notes=notes))


def test_decode_patch_body_parses_json_object():
    payload = decode_patch_body(b'{"patch_version": "1.2.3"}')
    assert payload == {"patch_version": "1.2.3"}
    with pytest.raises(PatchValidationError) as exc:
        decode_patch_body(b"[]")
    assert exc.value.code == "invalid_payload"
