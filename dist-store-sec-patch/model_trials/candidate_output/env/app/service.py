"""Business logic for applying storage patches with audit coverage."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from audit import PATCH_ACTION, write_audit
from authz import (
    Principal,
    authorize_node_access,
    authorize_patch_scope,
    resolve_principal,
)
from config import Settings
from models import PatchRecord, StorageNode
from patch_validator import PatchValidationError, decode_patch_body, validate_patch_payload

ANONYMOUS_USER = "anonymous"


@dataclass(frozen=True)
class PatchResult:
    status_code: int
    body: dict[str, Any]
    request_id: str
    audit_id: str | None


def _detail_json(detail: dict[str, Any]) -> str:
    return json.dumps(detail, ensure_ascii=False, sort_keys=True)


def _audit_denied(
    session: Session, request_id: str, user_id: str, code: str
) -> PatchResult:
    record = write_audit(
        session,
        request_id=request_id,
        user_id=user_id,
        action=PATCH_ACTION,
        result="denied",
        detail=_detail_json({"reason": code}),
    )
    session.commit()
    return PatchResult(
        status_code=403 if code != "unauthorized" else 401,
        body={"detail": code},
        request_id=request_id,
        audit_id=record.id,
    )


def _audit_rejected(
    session: Session, request_id: str, user_id: str, status_code: int, code: str
) -> PatchResult:
    record = write_audit(
        session,
        request_id=request_id,
        user_id=user_id,
        action=PATCH_ACTION,
        result="rejected",
        detail=_detail_json({"reason": code}),
    )
    session.commit()
    return PatchResult(
        status_code=status_code,
        body={"detail": code},
        request_id=request_id,
        audit_id=record.id,
    )


def apply_patch(
    session: Session,
    *,
    raw_body: bytes | str | None,
    api_key: str | None,
    request_id: str,
    settings: Settings,
) -> PatchResult:
    """Run the full write path and guarantee an audit row for every attempt."""

    principal: Principal | None = resolve_principal(session, api_key)
    if principal is None:
        return _audit_denied(session, request_id, ANONYMOUS_USER, "unauthorized")

    try:
        authorize_patch_scope(principal)
    except HTTPException as exc:
        return _audit_denied(
            session, request_id, principal.user_id, str(exc.detail)
        )

    try:
        payload = decode_patch_body(
            raw_body, max_body_bytes=settings.max_patch_body_bytes
        )
        data = validate_patch_payload(
            payload,
            max_notes_chars=settings.max_notes_chars,
            max_nodes_per_patch=settings.max_nodes_per_patch,
        )
    except PatchValidationError as exc:
        return _audit_rejected(
            session, request_id, principal.user_id, exc.status_code, exc.code
        )

    node_keys: list[str] = data["nodes"]
    for node_key in node_keys:
        try:
            authorize_node_access(principal, node_key)
        except HTTPException as exc:
            return _audit_denied(
                session, request_id, principal.user_id, str(exc.detail)
            )

    existing_rows = session.execute(
        select(StorageNode.node_key).where(StorageNode.node_key.in_(node_keys))
    ).scalars()
    existing = set(existing_rows)
    missing = [node_key for node_key in node_keys if node_key not in existing]
    if missing:
        return _audit_rejected(
            session, request_id, principal.user_id, 404, "node_not_found"
        )

    created_at = datetime.now(timezone.utc).isoformat()
    patch_ids: list[str] = []
    for node_key in node_keys:
        patch_id = str(uuid.uuid4())
        patch_ids.append(patch_id)
        session.add(
            PatchRecord(
                id=patch_id,
                node_key=node_key,
                patch_version=data["patch_version"],
                package_name=data["package_name"],
                checksum_sha256=data["checksum_sha256"],
                notes=data["notes"],
                requested_by=principal.user_id,
                request_id=request_id,
                status="applied",
                created_at=created_at,
            )
        )
    session.flush()

    audit_record = write_audit(
        session,
        request_id=request_id,
        user_id=principal.user_id,
        action=PATCH_ACTION,
        result="success",
        detail=_detail_json({"patch_ids": patch_ids, "nodes": node_keys}),
    )
    session.commit()

    return PatchResult(
        status_code=201,
        body={
            "status": "applied",
            "request_id": request_id,
            "audit_id": audit_record.id,
            "patch_ids": patch_ids,
            "nodes": node_keys,
        },
        request_id=request_id,
        audit_id=audit_record.id,
    )
