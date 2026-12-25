"""Membership ledger domain: append-only, fully linked per-user chain."""
from __future__ import annotations


class LedgerChainError(Exception):
    """Raised when an existing ledger head does not match users.membership_seq."""


def append_entry(
    conn,
    user_id: int,
    order_id: int | None,
    entry_type: str,
    amount_cents: int,
) -> dict:
    """Append the next ledger entry for ``user_id`` inside the caller's transaction.

    Locks the user row first so concurrent appends for the same user get
    strictly increasing ``membership_seq`` values and a linear
    ``prev_ledger_id`` chain.
    """
    with conn.cursor() as cur:
        cur.execute(
            "SELECT membership_seq FROM users WHERE id = %s FOR UPDATE",
            (user_id,),
        )
        row = cur.fetchone()
        if row is None:
            raise LookupError(f"user {user_id} not found")
        current_seq = int(row[0])
        cur.execute(
            "SELECT ledger_id, membership_seq FROM ledger_entries "
            "WHERE user_id = %s ORDER BY membership_seq DESC LIMIT 1",
            (user_id,),
        )
        last = cur.fetchone()
        if current_seq == 0:
            if last is not None:
                raise LedgerChainError(f"user {user_id} has head 0 but ledger rows exist")
            prev_ledger_id = None
        else:
            if last is None or int(last[1]) != current_seq:
                raise LedgerChainError(
                    f"ledger head mismatch for user {user_id}: "
                    f"users.membership_seq={current_seq}"
                )
            prev_ledger_id = int(last[0])
        next_seq = current_seq + 1
        cur.execute(
            "INSERT INTO ledger_entries "
            "(user_id, order_id, membership_seq, prev_ledger_id, entry_type, amount_cents) "
            "VALUES (%s, %s, %s, %s, %s, %s) RETURNING ledger_id",
            (user_id, order_id, next_seq, prev_ledger_id, entry_type, amount_cents),
        )
        ledger_id = int(cur.fetchone()[0])
        cur.execute(
            "UPDATE users SET membership_seq = %s WHERE id = %s",
            (next_seq, user_id),
        )
    return {
        "ledger_id": ledger_id,
        "user_id": user_id,
        "order_id": order_id,
        "membership_seq": next_seq,
        "prev_ledger_id": prev_ledger_id,
        "entry_type": entry_type,
        "amount_cents": amount_cents,
    }
