"""SQLAlchemy engine/session helpers shared by the app and tests."""

from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool


class Base(DeclarativeBase):
    pass


def build_engine(database_url: str, *, echo: bool = False) -> Engine:
    connect_args = {}
    kwargs = {}
    if database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
        if ":memory:" in database_url:
            kwargs["poolclass"] = StaticPool
    return create_engine(
        database_url, echo=echo, future=True, connect_args=connect_args, **kwargs
    )


def build_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


def create_all(engine: Engine) -> None:
    # Importing models here guarantees they are registered on Base.metadata.
    import models  # noqa: F401

    Base.metadata.create_all(engine)


def drop_all(engine: Engine) -> None:
    import models  # noqa: F401

    Base.metadata.drop_all(engine)


def execute_sql_script(engine: Engine, sql_text: str) -> None:
    """Execute a ';'-separated SQL script (used by seed.sql in local/mock mode)."""
    statements = [part.strip() for part in sql_text.split(";") if part.strip()]
    with engine.begin() as connection:
        for statement in statements:
            connection.exec_driver_sql(statement)
