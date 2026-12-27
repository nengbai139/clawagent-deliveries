"""Patch application workflow: authz -> body bounds -> schema -> DB write -> audit."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from audit import ANONYMOUS_USER, PATCH_ACTION, resolve_request_id, utc_now_iso, write_audit
from authz import (
    Principal,
    authorize_node_access,
    authorize_patch_scope,
    resolve_principal,
)
from config import Settings
from models import PatchRecord, StorageNode
from patch_validator import ValidationResult, decode_patch_body, validate_patch_payload


@dataclass(frozen=True)
class ApplyResult:
    status_code: int
    body: dict[str, Any]


def _error_body(
    error_code: str,
    message: str,
    request_id: str,
    *,
    issues: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "error": error_code,
        "message": message,
        "request_id": request_id,
    }
    if issues is not None:
        body["issues"] = issues
    return body


def _issues_to_dicts(result: ValidationResult) -> list[dict[str, str]]:
    return [
        {"field": issue.field, "code": issue.code, "message": issue.message}
        for issue in result.issues
    ]


def _audit(
    session: Session,
    *,
    request_id: str,
    user_id: str,
    result: str,
    detail: str,
) -> str:
    row = write_audit(
        session,
        request_id=request_id,
        user_id=user_id,
        action=PATCH_ACTION,
        result=result,
        detail=detail,
    )
    return row.id


def apply_patch(
    session: Session,
    settings: Settings,
    *,
    api_key: str | None,
    request_id_header: str | None,
    raw_body: bytes,
) -> ApplyResult:
    """Run the complete patch-apply flow and return the HTTP result.

    The caller owns the transaction and must commit (or roll back) the session.
    """
    request_id = resolve_request_id(request_id_header)
    principal = resolve_principal(session, api_key)
    user_id = principal.user_id if principal is not None else ANONYMOUS_USER

    scope_decision = authorize_patch_scope(principal)
    if not scope_decision.allowed:
        assert scope_decision.error_code is not None
        _audit(
            session,
            request_id=request_id,
            user_id=user_id,
            result="denied",
            detail=scope_decision.error_code,
        )
        return ApplyResult(
            scope_decision.status_code,
            _error_body(scope_decision.error_code, scope_decision.reason, request_id),
        )
    assert principal is not None

    body_failure, payload = decode_patch_body(
        raw_body, max_body_bytes=settings.max_patch_body_bytes
    )
    if body_failure is not None:
        first_code = body_failure.issues[0].code
        status_code = 413 if first_code == "body_too_large" else 400
        _audit(
            session,
            request_id=request_id,
            user_id=user_id,
            result="rejected",
            detail=first_code,
        )
        return ApplyResult(
            status_code,
            _error_body(
                first_code,
                body_failure.issues[0].message,
                request_id,
                issues=_issues_to_dicts(body_failure),
            ),
        )

    validation = validate_patch_payload(
        payload,
        max_notes_chars=settings.max_notes_chars,
        max_nodes_per_patch=settings.max_nodes_per_patch,
    )
    if not validation.ok or validation.cleaned is None:
        first_code = validation.issues[0].code if validation.issues else "validation_error"
        _audit(
            session,
            request_id=request_id,
            user_id=user_id,
            result="rejected",
            detail=",".join(validation.error_codes()),
        )
        return ApplyResult(
            400,
            _error_body(
                "validation_error",
                f"patch payload failed validation: {first_code}",
                request_id,
                issues=_issues_to_dicts(validation),
            ),
        )

    cleaned = validation.cleaned
    nodes: list[str] = list(cleaned["nodes"])
    for node_key in nodes:
        decision = authorize_node_access(principal, node_key)
        if not decision.allowed:
            assert decision.error_code is not None
            _audit(
                session,
                request_id=request_id,
                user_id=user_id,
                result="denied",
                detail=f"{decision.error_code}:{node_key}",
            )
            return ApplyResult(
                decision.status_code,
                _error_body(decision.error_code, decision.reason, request_id),
            )

    existing_nodes = set(
        session.scalars(
            select(StorageNode.node_key).where(StorageNode.node_key.in_(nodes))
        ).all()
    )
    missing = [node_key for node_key in nodes if node_key not in existing_nodes]
    if missing:
        _audit(
            session,
            request_id=request_id,
            user_id=user_id,
            result="rejected",
            detail=f"node_not_found:{','.join(missing)}",
        )
        return ApplyResult(
            404,
            _error_body(
                "node_not_found",
                f"unknown storage node(s): {', '.join(missing)}",
                request_id,
            ),
        )

    created_ids: list[str] = []
    now = utc_now_iso()
    for node_key in nodes:
        record = PatchRecord(
            id=uuid.uuid4().hex,
            node_key=node_key,
            patch_version=cleaned["patch_version"],
            package_name=cleaned["package_name"],
            checksum_sha256=cleaned["checksum_sha256"],
            notes=cleaned["notes"],
            requested_by=principal.user_id,
            request_id=request_id,
            status="applied",
            created_at=now,
        )
        session.add(record)
        created_ids.append(record.id)

    detail = json.dumps(
        {
            "nodes": nodes,
            "patch_version": cleaned["patch_version"],
            "package_name": cleaned["package_name"],
        },
        sort_keys=True,
    )
    audit_id = _audit(
        session,
        request_id=request_id,
        user_id=user_id,
        result="success",
        detail=detail,
    )
    session.flush()
    return ApplyResult(
        201,
        {
            "status": "applied",
            "request_id": request_id,
            "audit_id": audit_id,
            "patch_ids": created_ids,
            "nodes": nodes,
        },
    )


def list_storage_nodes(session: Session, principal: Principal) -> list[dict[str, str]]:
    nodes = session.scalars(select(StorageNode).order_by(StorageNode.node_key)).all()
    return [
        {
            "node_key": node.node_key,
            "rack": node.rack,
            "status": node.status,
            "agent_version": node.agent_version,
        }
        for node in nodes
    ]
