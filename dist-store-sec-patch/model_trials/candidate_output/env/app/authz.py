"""Authentication and authorization for the storage patch control plane.

Authentication is performed by hashing the presented API key with SHA-256 and
comparing the digest against ``users.api_key_hash``. Plaintext keys are never
stored or compared. Authorization follows a default-deny ordering:

1. missing/unknown token -> 401 ``unauthorized``
2. inactive account -> 403 ``user_disabled``
3. missing scope -> 403 ``missing_scope``
4. node outside ``allowed_nodes`` -> 403 ``node_not_allowed``
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from models import User


@dataclass(frozen=True)
class Principal:
    """Authenticated caller reconstructed from the database."""

    user_id: str
    username: str
    role: str
    scopes: frozenset[str]
    allowed_nodes: frozenset[str]
    active: bool


def hash_api_key(api_key: str) -> str:
    """Return the lowercase SHA-256 hex digest of an API key."""

    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()


def _parse_csv(raw: str | None) -> frozenset[str]:
    if not raw:
        return frozenset()
    return frozenset(part.strip() for part in raw.split(",") if part.strip())


def _to_principal(user: User) -> Principal:
    return Principal(
        user_id=user.id,
        username=user.username,
        role=user.role,
        scopes=_parse_csv(user.scopes),
        allowed_nodes=_parse_csv(user.allowed_nodes),
        active=bool(user.active),
    )


def resolve_principal(session: Session, api_key: str | None) -> Principal | None:
    """Resolve an API key to a Principal, or ``None`` when it is unknown."""

    if not isinstance(api_key, str) or api_key == "":
        return None
    digest = hash_api_key(api_key)
    user = session.execute(
        select(User).where(User.api_key_hash == digest)
    ).scalar_one_or_none()
    if user is None:
        return None
    return _to_principal(user)


def _require_principal(principal: Principal | None) -> Principal:
    if principal is None:
        raise HTTPException(status_code=401, detail="unauthorized")
    return principal


def authorize_scope(principal: Principal | None, required_scope: str) -> Principal:
    """Ensure the principal is active and holds ``required_scope``."""

    principal = _require_principal(principal)
    if not principal.active:
        raise HTTPException(status_code=403, detail="user_disabled")
    if required_scope not in principal.scopes:
        raise HTTPException(status_code=403, detail="missing_scope")
    return principal


def authorize_patch_scope(principal: Principal | None) -> Principal:
    """Ensure the principal is active and allowed to apply patches."""

    return authorize_scope(principal, "patch:write")


def authorize_node_access(principal: Principal | None, node_key: str) -> Principal:
    """Ensure ``node_key`` is within the principal's allowed node set."""

    principal = _require_principal(principal)
    if not principal.active:
        raise HTTPException(status_code=403, detail="user_disabled")
    if "*" in principal.allowed_nodes:
        return principal
    if node_key not in principal.allowed_nodes:
        raise HTTPException(status_code=403, detail="node_not_allowed")
    return principal


def authorize_patch_write(principal: Principal | None, node_key: str) -> Principal:
    """Full write authorization for a single node (scope + node access)."""

    principal = authorize_patch_scope(principal)
    return authorize_node_access(principal, node_key)
