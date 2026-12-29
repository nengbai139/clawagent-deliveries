"""账户余额服务：按 (account_no, period) 维护余额，使用行锁串行化并发更新。"""
from __future__ import annotations


def get_balance(conn, account_no: str, period: str) -> int:
    row = conn.execute(
        "SELECT balance_cents FROM account_balance "
        "WHERE account_no = %s AND period = %s",
        (account_no, period),
    ).fetchone()
    return int(row[0]) if row is not None else 0


def ensure_balance_row(conn, account_no: str, period: str) -> None:
    conn.execute(
        "INSERT INTO account_balance (account_no, period, balance_cents) "
        "VALUES (%s, %s, %s) "
        "ON CONFLICT (account_no, period) DO NOTHING",
        (account_no, period, 0),
    )


def lock_balance(conn, account_no: str, period: str) -> int:
    ensure_balance_row(conn, account_no, period)
    row = conn.execute(
        "SELECT balance_cents FROM account_balance "
        "WHERE account_no = %s AND period = %s FOR UPDATE",
        (account_no, period),
    ).fetchone()
    return int(row[0])


def apply_delta(conn, account_no: str, period: str, delta_cents: int) -> int:
    current = lock_balance(conn, account_no, period)
    new_balance = current + int(delta_cents)
    conn.execute(
        "UPDATE account_balance SET balance_cents = %s, updated_at = CURRENT_TIMESTAMP "
        "WHERE account_no = %s AND period = %s",
        (new_balance, account_no, period),
    )
    return new_balance
