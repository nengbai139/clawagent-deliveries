"""Shared constants and payload builders for the reference test-suite."""

from __future__ import annotations

TOKEN_ADMIN = "tok-alice-admin"
TOKEN_OPERATOR = "tok-bob-operator"
TOKEN_VIEWER = "tok-carol-viewer"
TOKEN_DISABLED = "tok-dave-disabled"

VALID_CHECKSUM = "a" * 64


def valid_payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "patch_version": "1.4.2",
        "package_name": "storage-agent",
        "checksum_sha256": VALID_CHECKSUM,
        "nodes": ["node-1"],
        "notes": "synthetic security patch",
    }
    payload.update(overrides)
    return payload


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
