"""Connection opening, session timeouts and bounded retry helper."""
from __future__ import annotations

import time
from typing import Callable, TypeVar

import psycopg2
from psycopg2 import errors

from .config import Config

T = TypeVar("T")
RETRYABLE = (errors.SerializationFailure, errors.DeadlockDetected)


def connect(dsn: str | None = None, config: Config | None = None):
    """Open a connection and apply configured statement/lock timeouts."""
    cfg = config or Config.from_env()
    conn = psycopg2.connect(dsn or cfg.database_url)
    conn.autocommit = False
    with conn.cursor() as cur:
        cur.execute("SET statement_timeout = %s", (cfg.statement_timeout_ms,))
        cur.execute("SET lock_timeout = %s", (cfg.lock_timeout_ms,))
    conn.commit()
    return conn


def run_transaction(dsn: str, fn: Callable[[object], T], config: Config | None = None) -> T:
    """Run ``fn(conn)`` in one transaction, retrying only transient conflicts.

    Business failures (for example ``InsufficientStock`` or a foreign-key
    violation) are rolled back and re-raised immediately; only serialization
    failures and deadlocks consume the configured retry budget.
    """
    cfg = config or Config.from_env()
    attempt = 0
    while True:
        conn = None
        try:
            conn = connect(dsn, cfg)
            try:
                result = fn(conn)
                conn.commit()
                return result
            except Exception:
                conn.rollback()
                raise
        except RETRYABLE:
            if attempt >= cfg.max_retries:
                raise
            attempt += 1
            time.sleep(cfg.retry_backoff_seconds * attempt)
        finally:
            if conn is not None:
                conn.close()
