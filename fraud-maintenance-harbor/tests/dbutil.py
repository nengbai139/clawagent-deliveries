"""Shared SQLite / module-loading helpers for the fraud-maintenance task."""
from __future__ import annotations

import contextlib
import datetime as dt
import importlib.util
import os
import sqlite3
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MIGRATIONS_DIR = ROOT / "env" / "migrations"
DEFAULT_ENGINE = ROOT / "solution" / "scoring_engine.py"

MAX_AMOUNT = 9223372036854775807
BASE_TIME = dt.datetime(2026, 1, 1, 12, 0, 0, tzinfo=dt.timezone.utc)


def iso(moment: dt.datetime) -> str:
    return moment.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


BASE_ISO = iso(BASE_TIME)


def ts(hours: float = 0.0, seconds: float = 0.0) -> str:
    return iso(BASE_TIME + dt.timedelta(hours=hours, seconds=seconds))


def connect(db_path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), timeout=30.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 30000")
    return conn


def apply_sql_file(conn: sqlite3.Connection, path) -> None:
    conn.executescript(Path(path).read_text(encoding="utf-8"))


def apply_migrations(conn: sqlite3.Connection, through: int = 2) -> None:
    apply_sql_file(conn, MIGRATIONS_DIR / "001_init.up.sql")
    if through >= 2:
        apply_sql_file(conn, MIGRATIONS_DIR / "002_add_audit.up.sql")


@contextlib.contextmanager
def fresh_db(through: int = 2):
    """Yield ``(connection, db_path)`` on a brand-new empty migrated SQLite db."""
    with tempfile.TemporaryDirectory(prefix="fraud-harbor-") as tmp:
        db_path = Path(tmp) / "fraud.db"
        conn = connect(db_path)
        apply_migrations(conn, through=through)
        try:
            yield conn, db_path
        finally:
            conn.close()


def load_engine(path=None):
    """Load the scoring engine module under test.

    Resolution order: explicit ``path`` -> ``SCORING_ENGINE_PATH`` env var ->
    the normal ``solution.scoring_engine`` import.  The normal import keeps the
    canonical module name so mutation testing can map trampoline hits; explicit
    paths (grader runs on another candidate) create a fresh module per call.
    """
    explicit = path or os.environ.get("SCORING_ENGINE_PATH")
    if explicit:
        target = Path(explicit)
        if not target.exists():
            raise FileNotFoundError(f"scoring engine not found: {target}")
        module_name = f"scoring_engine_under_test_{time.time_ns()}"
        spec = importlib.util.spec_from_file_location(module_name, target)
        if spec is None or spec.loader is None:
            raise ImportError(f"cannot load module from {target}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    try:
        import solution.scoring_engine as module
        return module
    except Exception:
        if not DEFAULT_ENGINE.exists():
            raise FileNotFoundError(f"scoring engine not found: {DEFAULT_ENGINE}")
        module_name = f"scoring_engine_under_test_{time.time_ns()}"
        spec = importlib.util.spec_from_file_location(module_name, DEFAULT_ENGINE)
        if spec is None or spec.loader is None:
            raise ImportError(f"cannot load module from {DEFAULT_ENGINE}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module


def insert_user(conn, user_id: int = 1, username: str | None = None,
                risk_level: str = "low", created_at: str = BASE_ISO) -> int:
    conn.execute(
        "INSERT INTO users (user_id, username, risk_level, created_at) VALUES (?, ?, ?, ?)",
        (user_id, username or f"user_{user_id}", risk_level, created_at),
    )
    return user_id


def insert_rule(conn, rule_id: str, channel: str = "*",
                min_amount_cents: int = 0, max_amount_cents: int = MAX_AMOUNT,
                risk_weight: int = 10, active: int = 1, version: int = 1,
                rule_name: str | None = None, updated_at: str = BASE_ISO) -> str:
    conn.execute(
        "INSERT INTO rules (rule_id, rule_name, channel, min_amount_cents, max_amount_cents, "
        "risk_weight, active, version, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (rule_id, rule_name or rule_id, channel, min_amount_cents, max_amount_cents,
         risk_weight, active, version, updated_at),
    )
    return rule_id


def make_txn(txn_id: str = "TXN-1", user_id: int = 1, amount_cents: int = 1000,
             channel: str = "card", merchant_id: str = "M-1",
             device_id: str | None = "D-1", ip_address: str | None = "10.0.0.1",
             created_at: str = BASE_ISO) -> dict:
    return {
        "txn_id": txn_id,
        "user_id": user_id,
        "amount_cents": amount_cents,
        "channel": channel,
        "merchant_id": merchant_id,
        "device_id": device_id,
        "ip_address": ip_address,
        "created_at": created_at,
    }


def insert_txn_row(conn, txn: dict, status: str = "approved") -> str:
    conn.execute(
        "INSERT INTO transactions (txn_id, user_id, amount_cents, channel, merchant_id, "
        "device_id, ip_address, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (txn["txn_id"], txn["user_id"], txn["amount_cents"], txn["channel"],
         txn["merchant_id"], txn.get("device_id"), txn.get("ip_address"),
         status, txn["created_at"]),
    )
    return txn["txn_id"]
