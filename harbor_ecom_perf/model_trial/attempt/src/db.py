"""Database engine and session factory (reference solution: tuned pool)."""
from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from .config import get_database_url, get_int_env

# Reference defaults: pool_size=20, max_overflow=20.
# Overridable via DB_POOL_SIZE / DB_MAX_OVERFLOW; restart required.
# Rollback to baseline: DB_POOL_SIZE=5 DB_MAX_OVERFLOW=10 (or restore workspace/src/db.py).
engine = create_engine(
    get_database_url(),
    pool_size=get_int_env("DB_POOL_SIZE", 20),
    max_overflow=get_int_env("DB_MAX_OVERFLOW", 20),
    pool_pre_ping=False,
    pool_recycle=1800,
    future=True,
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)
