"""共享数据库引擎工厂（PostgreSQL 14+ 与本地 SQLite 兼容模式）。"""

from __future__ import annotations

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine


def build_engine(database_url: str) -> Engine:
    kwargs: dict = {"future": True}
    if database_url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    engine = create_engine(database_url, **kwargs)
    if database_url.startswith("sqlite"):
        # SQLite 默认不校验外键；打开后行为与 PostgreSQL 一致。
        @event.listens_for(engine, "connect")
        def _sqlite_fk_on(dbapi_conn, _record):  # pragma: no cover - 驱动回调
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine
