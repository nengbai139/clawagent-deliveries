#!/usr/bin/env python3
"""Local fallback launcher (no Docker/PostgreSQL required).

Uses the same synthetic seed SQL and the same FastAPI app, backed by an
in-memory SQLite database. Behaviour is identical to the Compose stack for the
HTTP contract; only persistence is ephemeral.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ENV_DIR = Path(__file__).resolve().parents[1]
APP_DIR = ENV_DIR / "app"
SEED_SQL = ENV_DIR / "seed" / "seed.sql"
for path in (APP_DIR, ENV_DIR / "mock"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import uvicorn  # noqa: E402

from config import Settings  # noqa: E402
from db import build_engine, create_all, execute_sql_script  # noqa: E402


def build_engine_with_seed():
    engine = build_engine("sqlite+pysqlite:///:memory:")
    create_all(engine)
    execute_sql_script(engine, SEED_SQL.read_text(encoding="utf-8"))
    return engine


def main() -> int:
    os.environ.setdefault("APP_DATABASE_URL", "sqlite+pysqlite:///:memory:")
    os.environ.setdefault("APP_MAX_PATCH_BODY_BYTES", "4096")
    os.environ.setdefault("APP_MAX_NOTES_CHARS", "500")
    os.environ.setdefault("APP_MAX_NODES_PER_PATCH", "16")
    settings = Settings(
        database_url="sqlite+pysqlite:///:memory:",
        auto_create_schema=True,
        max_patch_body_bytes=Settings.from_env().max_patch_body_bytes,
        max_notes_chars=Settings.from_env().max_notes_chars,
        max_nodes_per_patch=Settings.from_env().max_nodes_per_patch,
    )
    engine = build_engine_with_seed()

    from main import create_app

    app = create_app(settings, engine=engine)
    port = int(os.environ.get("MOCK_PORT", "8080"))
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="info")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
