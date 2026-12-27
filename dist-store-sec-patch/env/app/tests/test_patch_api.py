"""End-to-end API, configuration, and synthetic-seed tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from config import Settings
from models import PatchRecord, StorageNode, User
from support import (
    TOKEN_ADMIN,
    TOKEN_OPERATOR,
    TOKEN_VIEWER,
    VALID_CHECKSUM,
    auth,
    valid_payload,
)

APP_DIR = Path(__file__).resolve().parents[1]


def test_healthz(client) -> None:
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_create_patch_persists_record(client, engine) -> None:
    response = client.post(
        "/api/storage/patches",
        json=valid_payload(notes="apply CVE-2026-0001 fix"),
        headers={**auth(TOKEN_OPERATOR), "X-Request-Id": "req-api-001"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "applied"
    assert body["nodes"] == ["node-1"]
    assert len(body["patch_ids"]) == 1
    assert response.headers["X-Request-Id"] == "req-api-001"

    with Session(engine) as session:
        record = session.get(PatchRecord, body["patch_ids"][0])
        assert record is not None
        assert record.node_key == "node-1"
        assert record.patch_version == "1.4.2"
        assert record.package_name == "storage-agent"
        assert record.checksum_sha256 == VALID_CHECKSUM
        assert record.requested_by == "u-bob"
        assert record.request_id == "req-api-001"
        assert record.status == "applied"


def test_multi_node_patch_creates_one_record_per_node(client, engine) -> None:
    response = client.post(
        "/api/storage/patches",
        json=valid_payload(nodes=["node-1", "node-2"]),
        headers={**auth(TOKEN_ADMIN), "X-Request-Id": "req-api-multi"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["nodes"] == ["node-1", "node-2"]
    assert len(body["patch_ids"]) == 2
    with Session(engine) as session:
        records = session.scalars(
            select(PatchRecord).where(PatchRecord.request_id == "req-api-multi")
        ).all()
        assert len(records) == 2
        assert {record.node_key for record in records} == {"node-1", "node-2"}


def test_x_api_key_header_is_supported(client) -> None:
    response = client.post(
        "/api/storage/patches",
        json=valid_payload(),
        headers={"X-API-Key": TOKEN_OPERATOR, "X-Request-Id": "req-api-key-001"},
    )
    assert response.status_code == 201


def test_nodes_endpoint_requires_valid_principal(client) -> None:
    assert client.get("/api/storage/nodes").status_code == 401
    assert (
        client.get("/api/storage/nodes", headers=auth("tok-bogus")).status_code == 401
    )
    assert (
        client.get("/api/storage/nodes", headers=auth(TOKEN_VIEWER)).status_code == 200
    )
    assert (
        client.get("/api/storage/nodes", headers=auth(TOKEN_OPERATOR)).status_code == 200
    )


def test_nodes_endpoint_returns_seeded_nodes(client) -> None:
    response = client.get("/api/storage/nodes", headers=auth(TOKEN_VIEWER))
    assert response.status_code == 200
    nodes = {item["node_key"]: item for item in response.json()["nodes"]}
    assert set(nodes) == {"node-1", "node-2", "node-3"}
    assert nodes["node-1"]["rack"] == "rack-a"
    assert nodes["node-3"]["status"] == "degraded"


def test_seed_contains_synthetic_users_and_nodes(engine) -> None:
    with Session(engine) as session:
        users = session.scalars(select(User).order_by(User.id)).all()
        nodes = session.scalars(select(StorageNode).order_by(StorageNode.node_key)).all()
    assert [user.username for user in users] == ["alice", "bob", "carol", "dave"]
    assert [bool(user.active) for user in users] == [True, True, True, False]
    assert [node.node_key for node in nodes] == ["node-1", "node-2", "node-3"]


def test_settings_from_env(monkeypatch) -> None:
    monkeypatch.setenv("APP_DATABASE_URL", "sqlite+pysqlite:///:memory:")
    monkeypatch.setenv("APP_MAX_PATCH_BODY_BYTES", "2048")
    monkeypatch.setenv("APP_MAX_NOTES_CHARS", "120")
    monkeypatch.setenv("APP_MAX_NODES_PER_PATCH", "4")
    monkeypatch.setenv("APP_AUTO_CREATE_SCHEMA", "false")
    settings = Settings.from_env()
    assert settings.database_url == "sqlite+pysqlite:///:memory:"
    assert settings.max_patch_body_bytes == 2048
    assert settings.max_notes_chars == 120
    assert settings.max_nodes_per_patch == 4
    assert settings.auto_create_schema is False


def test_settings_reject_out_of_range_env(monkeypatch) -> None:
    monkeypatch.setenv("APP_MAX_PATCH_BODY_BYTES", "10")
    with pytest.raises(ValueError):
        Settings.from_env()


def test_core_modules_do_not_embed_synthetic_tokens() -> None:
    core_files = [
        "config.py",
        "db.py",
        "models.py",
        "authz.py",
        "patch_validator.py",
        "audit.py",
        "service.py",
        "main.py",
    ]
    for name in core_files:
        source = (APP_DIR / name).read_text(encoding="utf-8")
        assert "tok-" not in source, name
        assert "password" not in source.lower(), name
