"""数据库连接、迁移执行、任务状态握手与陈旧会话清理的共享工具。"""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Iterable

import psycopg
from psycopg import conninfo
from psycopg import sql

import config
import pg_local


def get_dsn() -> str:
    if config.EXPLICIT_DSN:
        return config.EXPLICIT_DSN
    return pg_local.ensure_cluster()


def connect(
    dsn: str | None = None,
    *,
    autocommit: bool = False,
    application_name: str | None = None,
) -> psycopg.Connection:
    target = dsn or get_dsn()
    kwargs: dict[str, object] = {"autocommit": autocommit}
    if application_name:
        kwargs["application_name"] = application_name
    return psycopg.connect(target, **kwargs)


def _admin_dsn(dsn: str) -> tuple[str, str]:
    info = conninfo.conninfo_to_dict(dsn)
    dbname = info.get("dbname") or "postgres"
    return conninfo.make_conninfo(dsn, dbname="postgres"), dbname


def reset_database(dsn: str | None = None) -> str:
    target = dsn or get_dsn()
    admin_dsn, dbname = _admin_dsn(target)
    with psycopg.connect(admin_dsn, autocommit=True) as conn:
        ident = sql.Identifier(dbname)
        conn.execute(sql.SQL(f"DROP DATABASE IF EXISTS {ident.as_string(conn)} WITH (FORCE)"))
        conn.execute(sql.SQL(f"CREATE DATABASE {ident.as_string(conn)}"))
    return target


def strip_sql_comments(sql_text: str) -> str:
    lines = []
    for line in sql_text.splitlines():
        idx = line.find("--")
        lines.append(line if idx < 0 else line[:idx])
    return "\n".join(lines)


def split_sql_statements(sql_text: str) -> list[str]:
    text = strip_sql_comments(sql_text)
    return [stmt.strip() for stmt in text.split(";") if stmt.strip()]


def run_sql_file(conn: psycopg.Connection, path: Path) -> int:
    statements = split_sql_statements(path.read_text(encoding="utf-8"))
    for stmt in statements:
        conn.execute(stmt)
    return len(statements)


def resolve_migration(step: str, direction: str = "up") -> Path:
    if direction not in {"up", "down"}:
        raise ValueError(f"unknown direction: {direction}")
    suffix = ".down.sql" if direction == "down" else ".sql"
    matches = []
    for path in sorted(config.MIGRATIONS_DIR.glob(f"{step}*.sql")):
        if direction == "up" and path.name.endswith(".down.sql"):
            continue
        if not path.name.endswith(suffix):
            continue
        matches.append(path)
    if len(matches) != 1:
        raise FileNotFoundError(
            f"migration step={step!r} direction={direction} matched {len(matches)} files: {matches}"
        )
    return matches[0]


def run_migration(step: str, direction: str = "up", dsn: str | None = None) -> int:
    path = resolve_migration(step, direction)
    with connect(dsn, autocommit=True) as conn:
        return run_sql_file(conn, path)


def state_set(conn: psycopg.Connection, key: str, value: str) -> None:
    conn.execute(
        """
        INSERT INTO emr_task_state (key, value) VALUES (%s, %s)
        ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value
        """,
        (key, value),
    )


def state_get(conn: psycopg.Connection, key: str) -> str | None:
    try:
        row = conn.execute(
            "SELECT value FROM emr_task_state WHERE key = %s", (key,)
        ).fetchone()
    except psycopg.errors.UndefinedTable:
        return None
    return None if row is None else row[0]


def wait_for_state(
    key: str, expected: str = "true", timeout: float | None = None
) -> bool:
    deadline = time.time() + (config.LOCK_WAIT_SECONDS if timeout is None else timeout)
    while time.time() < deadline:
        try:
            with connect(autocommit=True) as conn:
                if state_get(conn, key) == expected:
                    return True
        except psycopg.Error:
            pass
        time.sleep(0.1)
    return False


def stale_sessions(conn: psycopg.Connection, app_name: str) -> list[dict[str, object]]:
    rows = conn.execute(
        """
        SELECT pid, application_name, state, query_start,
               left(query, 120) AS query
          FROM pg_stat_activity
         WHERE datname = current_database()
           AND application_name = %s
           AND pid <> pg_backend_pid()
         ORDER BY pid
        """,
        (app_name,),
    ).fetchall()
    return [
        {
            "pid": r[0],
            "application_name": r[1],
            "state": r[2],
            "query_start": r[3],
            "query": r[4],
        }
        for r in rows
    ]


def terminate_sessions(app_name: str, dsn: str | None = None) -> dict[str, object]:
    """终止指定 application_name 在本库上的所有后端，并确认它们消失。"""
    started = time.time()
    terminated: list[int] = []
    with connect(dsn, autocommit=True) as conn:
        before = stale_sessions(conn, app_name)
        for row in before:
            pid = int(row["pid"])
            if conn.execute("SELECT pg_terminate_backend(%s)", (pid,)).fetchone()[0]:
                terminated.append(pid)
        deadline = time.time() + config.LOCK_WAIT_SECONDS
        remaining: list[dict[str, object]] = []
        while time.time() < deadline:
            remaining = stale_sessions(conn, app_name)
            if not remaining:
                break
            time.sleep(0.1)
        elapsed = round(time.time() - started, 3)
    if remaining:
        raise RuntimeError(f"stale sessions still alive after timeout: {remaining}")
    return {
        "terminated_pids": terminated,
        "remaining": remaining,
        "wait_seconds": elapsed,
    }


def count_rows(conn: psycopg.Connection, table: str) -> int:
    ident = sql.Identifier(table)
    row = conn.execute(sql.SQL("SELECT count(*) FROM {}").format(ident)).fetchone()
    assert row is not None
    return int(row[0])


def query_scalar(conn: psycopg.Connection, query: str, params: Iterable[object] = ()):
    row = conn.execute(query, tuple(params)).fetchone()
    return None if row is None else row[0]
