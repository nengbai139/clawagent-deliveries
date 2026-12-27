from __future__ import annotations

import pytest
from fastapi import HTTPException

import authz


def test_resolve_principal_known_token(session):
    principal = authz.resolve_principal(session, "tok-alice-admin")
    assert principal is not None
    assert principal.user_id == "u-alice"
    assert "patch:write" in principal.scopes
    assert "*" in principal.allowed_nodes


def test_resolve_principal_unknown_and_empty_token(session):
    assert authz.resolve_principal(session, "tok-not-real") is None
    assert authz.resolve_principal(session, None) is None
    assert authz.resolve_principal(session, "") is None


def test_hash_is_not_plaintext(session):
    digest = authz.hash_api_key("tok-alice-admin")
    assert digest != "tok-alice-admin"
    assert len(digest) == 64
    assert authz.resolve_principal(session, "tok-alice-admin").user_id == "u-alice"


def test_disabled_user_gets_403(session):
    principal = authz.resolve_principal(session, "tok-dave-disabled")
    assert principal is not None
    assert principal.active is False
    with pytest.raises(HTTPException) as exc:
        authz.authorize_patch_scope(principal)
    assert exc.value.status_code == 403
    assert exc.value.detail == "user_disabled"


def test_viewer_missing_write_scope(session):
    principal = authz.resolve_principal(session, "tok-carol-viewer")
    with pytest.raises(HTTPException) as exc:
        authz.authorize_patch_scope(principal)
    assert exc.value.status_code == 403
    assert exc.value.detail == "missing_scope"


def test_missing_principal_is_401():
    with pytest.raises(HTTPException) as exc:
        authz.authorize_patch_scope(None)
    assert exc.value.status_code == 401
    assert exc.value.detail == "unauthorized"


def test_node_access_allowlist(session):
    bob = authz.resolve_principal(session, "tok-bob-operator")
    authz.authorize_node_access(bob, "node-1")
    authz.authorize_patch_write(bob, "node-2")
    with pytest.raises(HTTPException) as exc:
        authz.authorize_node_access(bob, "node-3")
    assert exc.value.status_code == 403
    assert exc.value.detail == "node_not_allowed"


def test_admin_wildcard_allows_any_node(session):
    alice = authz.resolve_principal(session, "tok-alice-admin")
    authz.authorize_patch_write(alice, "node-3")
