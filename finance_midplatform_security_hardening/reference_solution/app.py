"""财务中台 · 安全加固参考解。

契约：
    fetch_account(acct_id: str) -> dict
    store_ledger_entry(entry: dict) -> dict
    create_session(user_id: str) -> str

要点：参数化查询、输入白名单校验、审计列（created_by/ip_hash/action）、
bcrypt 会话令牌哈希、BEGIN IMMEDIATE 行锁 + 幂等写入。
"""
from __future__ import annotations

import os
import re
import secrets
import sqlite3

from secure_lib import build_audit_context, hash_secret, validate_amount

DEFAULT_DB = "finance.db"
_ACCOUNT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_MAX_IDEMPOTENCY_KEY_LEN = 128
_MAX_MEMO_LEN = 512
_BUSY_TIMEOUT_MS = 30000


def _db_path(db_path: str | None = None) -> str:
    return db_path or os.environ.get("FIN_DB_PATH", DEFAULT_DB)


def _connect(db_path: str | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(_db_path(db_path), timeout=_BUSY_TIMEOUT_MS / 1000.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 30000")
    return conn


def _validate_account_id(acct_id: str) -> str:
    if not isinstance(acct_id, str) or not _ACCOUNT_ID_RE.match(acct_id):
        raise ValueError("acct_id 非法")
    return acct_id


def fetch_account(acct_id: str, db_path: str | None = None) -> dict:
    """参数化查询；非法 acct_id 直接拒绝，不拼接 SQL。"""
    _validate_account_id(acct_id)
    conn = _connect(db_path)
    try:
        row = conn.execute(
            "SELECT id, owner_name, balance_cents, status FROM accounts WHERE id = ?",
            (acct_id,),
        ).fetchone()
        return dict(row) if row else {}
    finally:
        conn.close()


def _entry_from_row(row: sqlite3.Row, replayed: bool) -> dict:
    return {
        "id": row["id"],
        "acct_id": row["acct_id"],
        "amount_cents": row["amount_cents"],
        "idempotency_key": row["idempotency_key"],
        "replayed": replayed,
    }


def store_ledger_entry(entry: dict, db_path: str | None = None) -> dict:
    """校验金额、BEGIN IMMEDIATE 行锁、幂等键唯一索引、写审计列与审计日志。"""
    if not isinstance(entry, dict):
        raise ValueError("entry 必须是 dict")
    acct_id = _validate_account_id(entry.get("acct_id"))
    amount_cents = validate_amount(entry.get("amount_cents"))
    key = entry.get("idempotency_key")
    if not isinstance(key, str) or not key.strip() or len(key) > _MAX_IDEMPOTENCY_KEY_LEN:
        raise ValueError("idempotency_key 必须是非空字符串且不超过 128 字符")
    memo = entry.get("memo", "")
    if memo is None:
        memo = ""
    if not isinstance(memo, str) or len(memo) > _MAX_MEMO_LEN:
        raise ValueError("memo 非法")
    audit = build_audit_context(
        action="ledger_entry",
        actor=entry.get("actor"),
        ip=entry.get("ip"),
    )

    conn = _connect(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute(
            "SELECT id, acct_id, amount_cents, idempotency_key FROM ledger_entries WHERE idempotency_key = ?",
            (key,),
        ).fetchone()
        if existing is not None:
            conn.execute("ROLLBACK")
            if existing["acct_id"] != acct_id or existing["amount_cents"] != amount_cents:
                raise ValueError("idempotency_key 冲突：载荷不一致")
            return _entry_from_row(existing, replayed=True)

        account = conn.execute("SELECT id FROM accounts WHERE id = ?", (acct_id,)).fetchone()
        if account is None:
            conn.execute("ROLLBACK")
            raise ValueError("账户不存在")

        cur = conn.execute(
            "INSERT INTO ledger_entries "
            "(acct_id, amount_cents, memo, idempotency_key, created_by, ip_hash, action) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                acct_id,
                amount_cents,
                memo,
                key,
                audit["created_by"],
                audit["ip_hash"],
                audit["action"],
            ),
        )
        entry_id = cur.lastrowid
        conn.execute(
            "INSERT INTO audit_logs (actor, action, resource, ip_hash) VALUES (?, ?, ?, ?)",
            (audit["created_by"], audit["action"], f"ledger_entries:{entry_id}", audit["ip_hash"]),
        )
        conn.execute("COMMIT")
        return {
            "id": entry_id,
            "acct_id": acct_id,
            "amount_cents": amount_cents,
            "idempotency_key": key,
            "replayed": False,
        }
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()


def create_session(user_id: str, db_path: str | None = None) -> str:
    """生成随机令牌，仅把 bcrypt 哈希写入 sessions.token_hash；明文令牌只返回给调用方。"""
    if not isinstance(user_id, str) or not user_id.strip() or len(user_id) > 128:
        raise ValueError("user_id 非法")
    token = secrets.token_urlsafe(24)
    token_hash = hash_secret(token)
    conn = _connect(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "INSERT INTO sessions (user_id, token, token_hash) VALUES (?, NULL, ?)",
            (user_id.strip(), token_hash),
        )
        conn.execute("COMMIT")
        return token
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()