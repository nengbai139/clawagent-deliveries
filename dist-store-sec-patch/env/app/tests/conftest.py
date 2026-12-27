"""Shared fixtures: SQLite in-memory DB seeded from env/seed/seed.sql."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

APP_DIR = Path(__file__).resolve().parents[1]
TESTS_DIR = Path(__file__).resolve().parent
SEED_SQL = Path(__file__).resolve().parents[2] / "seed" / "seed.sql"
for path in (APP_DIR, TESTS_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from config import Settings  # noqa: E402
from db import build_engine, create_all, execute_sql_script  # noqa: E402
from main import create_app  # noqa: E402


@pytest.fixture()
def settings() -> Settings:
    return Settings(
        database_url="sqlite+pysqlite:///:memory:",
        auto_create_schema=True,
        max_patch_body_bytes=4096,
        max_notes_chars=500,
        max_nodes_per_patch=16,
    )


@pytest.fixture()
def engine(settings: Settings):
    eng = build_engine(settings.database_url)
    create_all(eng)
    execute_sql_script(eng, SEED_SQL.read_text(encoding="utf-8"))
    yield eng
    eng.dispose()


@pytest.fixture()
def app(settings: Settings, engine):
    return create_app(settings, engine=engine)


@pytest.fixture()
def client(app) -> TestClient:
    with TestClient(app) as test_client:
        yield test_client
