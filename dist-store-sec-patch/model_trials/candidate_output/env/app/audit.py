"""Audit trail helpers for patch-write attempts."""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from models import AuditLog

REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
PATCH_ACTION = "patch.apply"
VALID_RESULTS = frozenset({"success", "denied", "rejected"})


def resolve_request_id(header_value: str | None) -> str:
    """Adopt a well-formed ``X-Request-Id`` header or generate a UUID."""

    if isinstance(header_value, str) and REQUEST_ID_RE.fullmatch(header_value):
        return header_value
    return str(uuid.uuid4())


def _require_text(name: str, value: Any) -> str:
    if not isinstance(value, str) or value.strip() == "":
        raise ValueError(f"{name} is required and must be a non-empty string")
    return value


def write_audit(
    session: Session,
    request_id: str,
    user_id: str,
    action: str,
    result: str,
    detail: str | None = None,
) -> AuditLog:
    """Persist one audit row; reject missing fields or an illegal result."""

    _require_text("request_id", request_id)
    _require_text("user_id", user_id)
    _require_text("action", action)
    _require_text("result", result)
    if action != PATCH_ACTION:
        raise ValueError(f"action must be {PATCH_ACTION!r}")
    if result not in VALID_RESULTS:
        raise ValueError(f"result must be one of {sorted(VALID_RESULTS)}")
    if detail is not None and not isinstance(detail, str):
        raise ValueError("detail must be a string or None")

    record = AuditLog(
        id=str(uuid.uuid4()),
        request_id=request_id,
        user_id=user_id,
        action=action,
        result=result,
        detail=detail,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    session.add(record)
    session.flush()
    return record
