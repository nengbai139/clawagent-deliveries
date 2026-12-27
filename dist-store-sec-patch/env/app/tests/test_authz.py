"""Authorization tests: 401/403 paths must never mutate patch_records."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from authz import (
    Principal,
    authorize_node_access,
    authorize_patch_scope,
    authorize_patch_write,
    resolve_principal,
)
from config import Settings
from db import build_session_factory
from models import PatchRecord
from support import (
    TOKEN_ADMIN,
    TOKEN_DISABLED,
    TOKEN_OPERATOR,
    TOKEN_VIEWER,
    auth,
    valid_payload,
)


def _patch_count(engine) -> int:
    with Session(engine) as session:
        return int(session.scalar(select(func.count()).select_from(PatchRecord)) or 0)


def test_missing_api_key_returns_401(client, engine) -> None:
    before = _patch_count(engine)
    response = client.post("/api/storage/patches", json=valid_payload())
    assert response.status_code == 401
    assert response.json()["error"] == "unauthorized"
    assert _patch_count(engine) == before


def test_unknown_api_key_returns_401(client, engine) -> None:
    before = _patch_count(engine)
    response = client.post(
        "/api/storage/patches",
        json=valid_payload(),
        headers=auth("tok-does-not-exist"),
    )
    assert response.status_code == 401
    assert response.json()["error"] == "unauthorized"
    assert _patch_count(engine) == before


def test_viewer_without_write_scope_returns_403_and_no_write(client, engine) -> None:
    before = _patch_count(engine)
    response = client.post(
        "/api/storage/patches",
        json=valid_payload(),
        headers=auth(TOKEN_VIEWER),
    )
    assert response.status_code == 403
    assert response.json()["error"] == "missing_scope"
    assert _patch_count(engine) == before


def test_disabled_operator_returns_403_and_no_write(client, engine) -> None:
    before = _patch_count(engine)
    response = client.post(
        "/api/storage/patches",
        json=valid_payload(nodes=["node-3"]),
        headers=auth(TOKEN_DISABLED),
    )
    assert response.status_code == 403
    assert response.json()["error"] == "user_disabled"
    assert _patch_count(engine) == before


def test_operator_cannot_patch_node_outside_allowlist(client, engine) -> None:
    before = _patch_count(engine)
    response = client.post(
        "/api/storage/patches",
        json=valid_payload(nodes=["node-3"]),
        headers=auth(TOKEN_OPERATOR),
    )
    assert response.status_code == 403
    assert response.json()["error"] == "node_not_allowed"
    assert _patch_count(engine) == before


def test_mixed_allowed_and_forbidden_nodes_rejects_whole_request(client, engine) -> None:
    before = _patch_count(engine)
    response = client.post(
        "/api/storage/patches",
        json=valid_payload(nodes=["node-1", "node-3"]),
        headers=auth(TOKEN_OPERATOR),
    )
    assert response.status_code == 403
    assert _patch_count(engine) == before


def test_operator_can_patch_allowed_node(client) -> None:
    response = client.post(
        "/api/storage/patches",
        json=valid_payload(nodes=["node-1"]),
        headers=auth(TOKEN_OPERATOR),
    )
    assert response.status_code == 201
    assert response.json()["status"] == "applied"


def test_admin_can_patch_any_seeded_node(client) -> None:
    response = client.post(
        "/api/storage/patches",
        json=valid_payload(nodes=["node-3"]),
        headers=auth(TOKEN_ADMIN),
    )
    assert response.status_code == 201


def test_unknown_node_for_admin_returns_404(client, engine) -> None:
    before = _patch_count(engine)
    response = client.post(
        "/api/storage/patches",
        json=valid_payload(nodes=["node-999"]),
        headers=auth(TOKEN_ADMIN),
    )
    assert response.status_code == 404
    assert response.json()["error"] == "node_not_found"
    assert _patch_count(engine) == before


def test_resolve_principal_hashes_key_and_loads_scopes(engine) -> None:
    sessions = build_session_factory(engine)
    with sessions() as session:
        principal = resolve_principal(session, TOKEN_OPERATOR)
    assert principal is not None
    assert principal.user_id == "u-bob"
    assert principal.scopes == frozenset({"patch:write", "patch:read"})
    assert principal.allowed_nodes == frozenset({"node-1", "node-2"})
    assert principal.active is True


def test_authorize_patch_write_unit_matrix() -> None:
    viewer = Principal(
        user_id="u-v",
        username="viewer",
        role="viewer",
        scopes=frozenset({"patch:read"}),
        allowed_nodes=frozenset({"*"}),
        active=True,
    )
    operator = Principal(
        user_id="u-o",
        username="operator",
        role="operator",
        scopes=frozenset({"patch:write"}),
        allowed_nodes=frozenset({"node-1"}),
        active=True,
    )
    disabled = Principal(
        user_id="u-d",
        username="disabled",
        role="operator",
        scopes=frozenset({"patch:write"}),
        allowed_nodes=frozenset({"*"}),
        active=False,
    )
    assert authorize_patch_write(None, "node-1").status_code == 401
    assert authorize_patch_scope(None).error_code == "unauthorized"
    assert authorize_patch_write(viewer, "node-1").error_code == "missing_scope"
    assert authorize_patch_write(disabled, "node-1").error_code == "user_disabled"
    assert authorize_node_access(operator, "node-1").allowed is True
    assert authorize_patch_write(operator, "node-2").error_code == "node_not_allowed"


def test_settings_defaults_are_not_secret(settings: Settings) -> None:
    assert settings.max_patch_body_bytes == 4096
    assert settings.max_notes_chars == 500
    assert "tok-" not in settings.database_url
