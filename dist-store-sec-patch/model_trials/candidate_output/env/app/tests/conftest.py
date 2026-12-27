"""Shared fixtures for the patch control-plane test suite."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

APP_DIR = Path(__file__).resolve().parents[1]
SEED_SQL = APP_DIR.parent / "seed" / "seed.sql"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from config import Settings  # noqa: E402
from db import (  # noqa: E402
    build_engine,
    build_session_factory,
    create_all,
    execute_sql_script,
)
from main import create_app  # noqa: E402


@pytest.fixture
def settings() -> Settings:
    return Settings(
        database_url="sqlite+pysqlite:///:memory:",
        auto_create_schema=True,
        max_patch_body_bytes=4096,
        max_notes_chars=500,
        max_nodes_per_patch=16,
        sql_echo=False,
    )


@pytest.fixture
def engine(settings: Settings):
    eng = build_engine(settings.database_url)
    create_all(eng)
    execute_sql_script(eng, SEED_SQL.read_text(encoding="utf-8"))
    yield eng
    eng.dispose()


@pytest.fixture
def session_factory(engine):
    return build_session_factory(engine)


@pytest.fixture
def session(session_factory):
    with session_factory() as sess:
        yield sess


@pytest.fixture
def client(engine, settings: Settings):
    app = create_app(settings, engine=engine)
    with TestClient(app) as test_client:
        yield test_client
