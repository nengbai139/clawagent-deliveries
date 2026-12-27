"""Schema and injection-boundary validation for patch payloads.

The validator is deliberately a pure function: it never touches the database
or the network, which makes every boundary case directly unit-testable.
Boundary classes covered (per task §3): minimum, maximum, empty, overlong.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

PATCH_VERSION_RE = re.compile(r"^v?\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$")
PACKAGE_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
CHECKSUM_RE = re.compile(r"^[0-9a-f]{64}$")
NODE_KEY_RE = re.compile(r"^node-[0-9]{1,3}$")

ALLOWED_FIELDS = frozenset(
    {"patch_version", "package_name", "checksum_sha256", "nodes", "notes"}
)

# Explicit deny-list for obvious SQL / shell / path-traversal payloads.
INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("sql_comment", re.compile(r"--|/\*|\*/")),
    ("sql_union", re.compile(r"\bunion\s+select\b", re.IGNORECASE)),
    ("sql_or_true", re.compile(r"\bor\s+['\"]?\w+['\"]?\s*=\s*['\"]?\w+", re.IGNORECASE)),
    ("sql_drop", re.compile(r"\bdrop\s+table\b", re.IGNORECASE)),
    ("shell_meta", re.compile(r"[;|`$()<>]")),
    ("shell_chain", re.compile(r"&&|\|\|")),
    ("path_traversal", re.compile(r"\.\./|\.\.\\")),
    ("control_char", re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\r\n]")),
)


@dataclass(frozen=True)
class ValidationIssue:
    field: str
    code: str
    message: str


@dataclass(frozen=True)
class ValidationResult:
    ok: bool
    issues: tuple[ValidationIssue, ...] = field(default_factory=tuple)
    cleaned: dict[str, Any] | None = None

    def error_codes(self) -> tuple[str, ...]:
        return tuple(issue.code for issue in self.issues)


def _issue(field_name: str, code: str, message: str) -> ValidationIssue:
    return ValidationIssue(field=field_name, code=code, message=message)


def _contains_injection(value: str) -> str | None:
    for name, pattern in INJECTION_PATTERNS:
        if pattern.search(value):
            return name
    return None


def validate_patch_payload(
    payload: Any,
    *,
    max_notes_chars: int = 500,
    max_nodes_per_patch: int = 16,
) -> ValidationResult:
    """Validate a decoded JSON patch payload.

    Returns ``ValidationResult.ok == True`` only when every field passes; on
    failure ``cleaned`` is ``None`` and ``issues`` enumerates every problem.
    """
    if not isinstance(payload, dict):
        return ValidationResult(
            False, (_issue("$", "not_an_object", "payload must be a JSON object"),)
        )
    if not payload:
        return ValidationResult(
            False, (_issue("$", "empty_payload", "payload must not be empty"),)
        )

    issues: list[ValidationIssue] = []
    for key in sorted(payload):
        if key not in ALLOWED_FIELDS:
            issues.append(_issue(key, "unknown_field", f"unknown field {key!r}"))

    raw_version = payload.get("patch_version")
    patch_version = ""
    if raw_version is None:
        issues.append(_issue("patch_version", "required", "patch_version is required"))
    elif not isinstance(raw_version, str) or raw_version.strip() == "":
        issues.append(_issue("patch_version", "empty", "patch_version must be a non-empty string"))
    elif len(raw_version) > 64:
        issues.append(_issue("patch_version", "too_long", "patch_version exceeds 64 chars"))
    elif not PATCH_VERSION_RE.fullmatch(raw_version.strip()):
        issues.append(
            _issue(
                "patch_version",
                "invalid_format",
                "patch_version must look like 1.2.3 or v1.2.3-rc1",
            )
        )
    else:
        patch_version = raw_version.strip()

    raw_package = payload.get("package_name")
    package_name = ""
    if raw_package is None:
        issues.append(_issue("package_name", "required", "package_name is required"))
    elif not isinstance(raw_package, str) or raw_package.strip() == "":
        issues.append(_issue("package_name", "empty", "package_name must be a non-empty string"))
    elif len(raw_package) > 64:
        issues.append(_issue("package_name", "too_long", "package_name exceeds 64 chars"))
    elif ".." in raw_package or not PACKAGE_RE.fullmatch(raw_package):
        issues.append(
            _issue(
                "package_name",
                "invalid_format",
                "package_name must match ^[a-z0-9][a-z0-9._-]{0,63}$ without '..'",
            )
        )
    else:
        package_name = raw_package

    raw_checksum = payload.get("checksum_sha256")
    checksum = ""
    if raw_checksum is None:
        issues.append(_issue("checksum_sha256", "required", "checksum_sha256 is required"))
    elif not isinstance(raw_checksum, str) or raw_checksum.strip() == "":
        issues.append(
            _issue("checksum_sha256", "empty", "checksum_sha256 must be a non-empty string")
        )
    elif len(raw_checksum) > 64:
        issues.append(_issue("checksum_sha256", "too_long", "checksum_sha256 exceeds 64 chars"))
    elif not CHECKSUM_RE.fullmatch(raw_checksum):
        issues.append(
            _issue(
                "checksum_sha256",
                "invalid_format",
                "checksum_sha256 must be 64 lowercase hex characters",
            )
        )
    else:
        checksum = raw_checksum

    raw_nodes = payload.get("nodes")
    nodes: list[str] = []
    if raw_nodes is None:
        issues.append(_issue("nodes", "required", "nodes is required"))
    elif not isinstance(raw_nodes, list):
        issues.append(_issue("nodes", "invalid_type", "nodes must be a list"))
    elif len(raw_nodes) == 0:
        issues.append(_issue("nodes", "empty", "nodes must contain at least one node"))
    elif len(raw_nodes) > max_nodes_per_patch:
        issues.append(
            _issue(
                "nodes",
                "too_many",
                f"nodes may contain at most {max_nodes_per_patch} entries",
            )
        )
    else:
        seen: set[str] = set()
        for index, item in enumerate(raw_nodes):
            field_name = f"nodes[{index}]"
            if not isinstance(item, str) or item.strip() == "":
                issues.append(_issue(field_name, "empty", "node key must be a non-empty string"))
            elif len(item) > 16:
                issues.append(_issue(field_name, "too_long", "node key exceeds 16 chars"))
            elif not NODE_KEY_RE.fullmatch(item):
                issues.append(
                    _issue(field_name, "invalid_format", "node key must match ^node-[0-9]{1,3}$")
                )
            elif item in seen:
                issues.append(_issue(field_name, "duplicate", f"duplicate node {item!r}"))
            else:
                seen.add(item)
                nodes.append(item)

    notes: str | None = None
    if "notes" in payload and payload["notes"] is not None:
        raw_notes = payload["notes"]
        if not isinstance(raw_notes, str):
            issues.append(_issue("notes", "invalid_type", "notes must be a string"))
        elif len(raw_notes) > max_notes_chars:
            issues.append(
                _issue(
                    "notes",
                    "too_long",
                    f"notes exceeds {max_notes_chars} chars",
                )
            )
        else:
            injection = _contains_injection(raw_notes)
            if injection:
                issues.append(
                    _issue(
                        "notes",
                        f"injection_{injection}",
                        "notes contains a disallowed injection/control sequence",
                    )
                )
            else:
                notes = raw_notes

    if issues:
        return ValidationResult(False, tuple(issues))
    return ValidationResult(
        True,
        (),
        {
            "patch_version": patch_version,
            "package_name": package_name,
            "checksum_sha256": checksum,
            "nodes": tuple(nodes),
            "notes": notes,
        },
    )


def decode_patch_body(
    raw_body: bytes,
    *,
    max_body_bytes: int = 4096,
) -> tuple[ValidationResult | None, Any]:
    """Decode a raw request body while enforcing the size/JSON boundaries.

    Returns ``(None, payload)`` on success, otherwise ``(failure_result, None)``.
    """
    if len(raw_body) == 0:
        return (
            ValidationResult(False, (_issue("$", "empty_body", "request body is empty"),)),
            None,
        )
    if len(raw_body) > max_body_bytes:
        return (
            ValidationResult(
                False,
                (
                    _issue(
                        "$",
                        "body_too_large",
                        f"request body exceeds {max_body_bytes} bytes",
                    ),
                ),
            ),
            None,
        )
    try:
        decoded = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return (
            ValidationResult(
                False,
                (_issue("$", "invalid_json", f"request body is not valid JSON: {exc}"),),
            ),
            None,
        )
    return None, decoded
