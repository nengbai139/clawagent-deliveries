"""Audit-trail writer.

Every patch write attempt (success, denial, validation rejection) produces one
``audit_logs`` row with the four mandatory fields:
``request_id``, ``user_id``, ``action``, ``result``.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from models import AuditLog

PATCH_ACTION = "patch.apply"
ALLOWED_RESULTS = frozenset({"success", "denied", "rejected", "error"})
REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
ANONYMOUS_USER = "anonymous"


def resolve_request_id(header_value: str | None) -> str:
    """Accept a caller-supplied request id only if it is safe, else generate one."""
    if header_value is not None:
        candidate = header_value.strip()
        if REQUEST_ID_RE.fullmatch(candidate):
            return candidate
    return uuid.uuid4().hex


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def write_audit(
    session: Session,
    *,
    request_id: str,
    user_id: str,
    action: str,
    result: str,
    detail: str | None = None,
    created_at: str | None = None,
) -> AuditLog:
    """Validate the mandatory fields and persist an audit row (flushed, not committed)."""
    if not request_id or not REQUEST_ID_RE.fullmatch(request_id):
        raise ValueError("audit request_id must be non-empty and match REQUEST_ID_RE")
    if not user_id:
        raise ValueError("audit user_id must be non-empty")
    if not action:
        raise ValueError("audit action must be non-empty")
    if result not in ALLOWED_RESULTS:
        raise ValueError(f"audit result {result!r} is not allowed")

    row = AuditLog(
        id=uuid.uuid4().hex,
        request_id=request_id,
        user_id=user_id,
        action=action,
        result=result,
        detail=detail,
        created_at=created_at or utc_now_iso(),
    )
    session.add(row)
    session.flush()
    return row
