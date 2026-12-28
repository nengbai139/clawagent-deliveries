"""Database engine and session factory (baseline: SQLAlchemy default pool)."""
from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from .config import get_database_url, get_int_env

# Baseline defaults: pool_size=5, max_overflow=10 (library defaults).
# Overridable via DB_POOL_SIZE / DB_MAX_OVERFLOW; restart required.
engine = create_engine(
    get_database_url(),
    pool_size=get_int_env("DB_POOL_SIZE", 5),
    max_overflow=get_int_env("DB_MAX_OVERFLOW", 10),
    pool_pre_ping=False,
    pool_recycle=1800,
    future=True,
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)
