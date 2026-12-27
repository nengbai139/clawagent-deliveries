"""Pure validation helpers for patch request bodies and payloads.

Nothing in this module touches the database or the network, which keeps the
boundary validation trivially unit-testable.
"""

from __future__ import annotations

import json
import re
from typing import Any

PATCH_VERSION_RE = re.compile(r"^v?\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?$")
PACKAGE_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
CHECKSUM_RE = re.compile(r"^[0-9a-f]{64}$")
NODE_KEY_RE = re.compile(r"^node-[0-9]{1,3}$")

ALLOWED_FIELDS = frozenset(
    {"patch_version", "package_name", "checksum_sha256", "nodes", "notes"}
)
REQUIRED_FIELDS = ("patch_version", "package_name", "checksum_sha256", "nodes")

# SQL / Shell / path-traversal patterns rejected in free-form notes.
FORBIDDEN_NOTES_RE = re.compile(
    r"--"
    r"|/\*"
    r"|\*/"
    r"|;"
    r"|\$\("
    r"|`"
    r"|&&"
    r"|\|\|"
    r"|\bunion\s+select\b"
    r"|\bor\s+1\s*=\s*1\b"
    r"|\bdrop\s+table\b"
    r"|\.\./"
    r"|\.\.\\",
    re.IGNORECASE,
)


class PatchValidationError(ValueError):
    """Raised when a patch request is rejected by boundary validation."""

    def __init__(self, code: str, message: str | None = None, *, status_code: int = 400):
        super().__init__(message or code)
        self.code = code
        self.status_code = status_code


def decode_patch_body(
    raw_body: bytes | str | None, *, max_body_bytes: int = 4096
) -> dict[str, Any]:
    """Decode a raw HTTP body into a JSON object within the size limit."""

    if raw_body is None:
        raw_body = b""
    if not isinstance(raw_body, (bytes, bytearray, str)):
        raise PatchValidationError("invalid_body", "body must be bytes or text")
    raw_bytes = raw_body.encode("utf-8") if isinstance(raw_body, str) else bytes(raw_body)
    if len(raw_bytes) > max_body_bytes:
        raise PatchValidationError(
            "body_too_large",
            f"request body exceeds {max_body_bytes} bytes",
            status_code=413,
        )
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise PatchValidationError("invalid_encoding", "body is not valid UTF-8") from exc
    if text.strip() == "":
        raise PatchValidationError("empty_body", "request body is empty")
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise PatchValidationError("invalid_json", "request body is not valid JSON") from exc
    if not isinstance(payload, dict):
        raise PatchValidationError("invalid_payload", "request body must be a JSON object")
    return payload


def _has_control_chars(value: str) -> bool:
    return any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in value)


def _validate_notes(notes: Any, *, max_notes_chars: int) -> str | None:
    if notes is None:
        return None
    if not isinstance(notes, str):
        raise PatchValidationError("invalid_notes", "notes must be a string")
    if len(notes) > max_notes_chars:
        raise PatchValidationError(
            "invalid_notes", f"notes exceeds {max_notes_chars} characters"
        )
    if _has_control_chars(notes):
        raise PatchValidationError("invalid_notes", "notes contains control characters")
    if FORBIDDEN_NOTES_RE.search(notes):
        raise PatchValidationError("invalid_notes", "notes contains a forbidden pattern")
    return notes


def validate_patch_payload(
    payload: Any,
    *,
    max_notes_chars: int = 500,
    max_nodes_per_patch: int = 16,
) -> dict[str, Any]:
    """Validate and normalize a decoded patch payload against the allowlist."""

    if not isinstance(payload, dict):
        raise PatchValidationError("invalid_payload", "payload must be a JSON object")

    unknown = sorted(set(payload) - ALLOWED_FIELDS)
    if unknown:
        raise PatchValidationError("unknown_field", f"unknown field(s): {', '.join(unknown)}")

    for field in REQUIRED_FIELDS:
        value = payload.get(field)
        if value is None or value == "" or value == []:
            raise PatchValidationError("missing_field", f"{field} is required")

    patch_version = payload["patch_version"]
    if not isinstance(patch_version, str) or len(patch_version) > 64:
        raise PatchValidationError("invalid_patch_version", "invalid patch_version")
    if PATCH_VERSION_RE.fullmatch(patch_version) is None:
        raise PatchValidationError("invalid_patch_version", "invalid patch_version")

    package_name = payload["package_name"]
    if not isinstance(package_name, str) or len(package_name) > 64:
        raise PatchValidationError("invalid_package_name", "invalid package_name")
    if ".." in package_name or PACKAGE_NAME_RE.fullmatch(package_name) is None:
        raise PatchValidationError("invalid_package_name", "invalid package_name")

    checksum = payload["checksum_sha256"]
    if not isinstance(checksum, str) or CHECKSUM_RE.fullmatch(checksum) is None:
        raise PatchValidationError("invalid_checksum", "invalid checksum_sha256")

    nodes_raw = payload["nodes"]
    if not isinstance(nodes_raw, list):
        raise PatchValidationError("invalid_nodes", "nodes must be a list")
    if len(nodes_raw) == 0:
        raise PatchValidationError("invalid_nodes", "nodes must not be empty")
    if len(nodes_raw) > max_nodes_per_patch:
        raise PatchValidationError(
            "invalid_nodes", f"at most {max_nodes_per_patch} nodes are allowed"
        )
    nodes: list[str] = []
    seen: set[str] = set()
    for item in nodes_raw:
        if not isinstance(item, str) or NODE_KEY_RE.fullmatch(item) is None:
            raise PatchValidationError("invalid_nodes", "invalid node key")
        if item in seen:
            raise PatchValidationError("invalid_nodes", "duplicate node key")
        seen.add(item)
        nodes.append(item)

    notes = _validate_notes(payload.get("notes"), max_notes_chars=max_notes_chars)

    return {
        "patch_version": patch_version,
        "package_name": package_name,
        "checksum_sha256": checksum,
        "nodes": nodes,
        "notes": notes,
    }
