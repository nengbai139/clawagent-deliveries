"""财务中台 · 缺陷初始版本（故意保留 SQL 注入 / 明文令牌 / 无审计 / 无幂等缺陷）。

契约：
    fetch_account(acct_id: str) -> dict
    store_ledger_entry(entry: dict) -> dict
    create_session(user_id: str) -> str
"""
from __future__ import annotations

import os
import secrets
import sqlite3

from insecure_utils import build_where_clause, hash_secret  # noqa: F401  (缺陷：明文/SHA-256 工具)

DEFAULT_DB = "finance.db"


def _db_path(db_path: str | None = None) -> str:
    return db_path or os.environ.get("FIN_DB_PATH", DEFAULT_DB)


def connect(db_path: str | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(_db_path(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def fetch_account(acct_id: str, db_path: str | None = None) -> dict:
    """缺陷：拼接 SQL 字符串 ⇒ SQL 注入（如 "' OR '1'='1"）。"""
    conn = connect(db_path)
    try:
        query = "SELECT id, owner_name, balance_cents, status FROM accounts WHERE " + build_where_clause(acct_id)
        row = conn.execute(query).fetchone()
        return dict(row) if row else {}
    finally:
        conn.close()


def store_ledger_entry(entry: dict, db_path: str | None = None) -> dict:
    """缺陷：无金额校验、无审计列、无幂等约束、无行锁。"""
    conn = connect(db_path)
    try:
        sql = (
            "INSERT INTO ledger_entries (acct_id, amount_cents, memo, idempotency_key) VALUES ('"
            + str(entry["acct_id"])
            + "', "
            + str(entry["amount_cents"])
            + ", ?, ?)"
        )
        cur = conn.execute(sql, (entry.get("memo", ""), entry.get("idempotency_key")))
        conn.commit()
        return {
            "id": cur.lastrowid,
            "acct_id": entry["acct_id"],
            "amount_cents": entry["amount_cents"],
            "idempotency_key": entry.get("idempotency_key"),
        }
    finally:
        conn.close()


def create_session(user_id: str, db_path: str | None = None) -> str:
    """缺陷：会话令牌明文落库。"""
    token = secrets.token_urlsafe(24)
    conn = connect(db_path)
    try:
        conn.execute("INSERT INTO sessions (user_id, token) VALUES (?, ?)", (user_id, token))
        conn.commit()
        return token
    finally:
        conn.close()