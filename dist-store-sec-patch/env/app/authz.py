"""Authentication and authorization for patch operations.

Rules (deny by default):
* Missing/unknown API key -> 401 ``unauthorized``.
* Disabled account, missing ``patch:write`` scope, or node outside the
  principal's allow-list -> 403 (no write to patch_records is performed).
* ``*`` in ``allowed_nodes`` grants every known storage node.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from models import User

WRITE_SCOPE = "patch:write"
READ_SCOPE = "patch:read"
AUDIT_SCOPE = "audit:read"
ALL_NODES = "*"


@dataclass(frozen=True)
class Principal:
    user_id: str
    username: str
    role: str
    scopes: frozenset[str]
    allowed_nodes: frozenset[str]
    active: bool


@dataclass(frozen=True)
class AuthzDecision:
    allowed: bool
    status_code: int
    error_code: str | None
    reason: str


def _split_csv(raw: str) -> frozenset[str]:
    return frozenset(part.strip() for part in raw.split(",") if part.strip())


def hash_api_key(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()


def resolve_principal(session: Session, api_key: str | None) -> Principal | None:
    """Look up a principal by opaque API key (only the SHA-256 hash is stored)."""
    if not api_key or not api_key.strip():
        return None
    digest = hash_api_key(api_key.strip())
    user = session.scalar(select(User).where(User.api_key_hash == digest))
    if user is None:
        return None
    return Principal(
        user_id=user.id,
        username=user.username,
        role=user.role,
        scopes=_split_csv(user.scopes),
        allowed_nodes=_split_csv(user.allowed_nodes),
        active=bool(user.active),
    )


def authorize_patch_scope(principal: Principal | None) -> AuthzDecision:
    """Coarse check performed before parsing a patch body."""
    if principal is None:
        return AuthzDecision(False, 401, "unauthorized", "missing or unknown API key")
    if not principal.active:
        return AuthzDecision(False, 403, "user_disabled", "account is disabled")
    if WRITE_SCOPE not in principal.scopes:
        return AuthzDecision(False, 403, "missing_scope", "missing patch:write scope")
    return AuthzDecision(True, 200, None, "authorized")


def authorize_node_access(principal: Principal, node_key: str) -> AuthzDecision:
    """Fine-grained node allow-list check, run after payload validation."""
    if not principal.active:
        return AuthzDecision(False, 403, "user_disabled", "account is disabled")
    if WRITE_SCOPE not in principal.scopes:
        return AuthzDecision(False, 403, "missing_scope", "missing patch:write scope")
    if ALL_NODES in principal.allowed_nodes or node_key in principal.allowed_nodes:
        return AuthzDecision(True, 200, None, "authorized")
    return AuthzDecision(
        False,
        403,
        "node_not_allowed",
        f"principal {principal.username} may not patch {node_key}",
    )


def authorize_patch_write(principal: Principal | None, node_key: str) -> AuthzDecision:
    """Combined check kept as a convenient pure function for callers/tests."""
    scope_decision = authorize_patch_scope(principal)
    if not scope_decision.allowed:
        return scope_decision
    assert principal is not None
    return authorize_node_access(principal, node_key)


def has_scope(principal: Principal | None, scope: str) -> bool:
    return bool(principal and principal.active and scope in principal.scopes)
