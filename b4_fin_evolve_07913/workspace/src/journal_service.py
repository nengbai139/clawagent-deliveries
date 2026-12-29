"""明细账服务：为每笔过账写入借贷两行分录。"""
from __future__ import annotations


def post_journal_lines(
    conn,
    *,
    entry_id: int,
    account_no: str,
    period: str,
    amount_cents: int,
    direction: str = "debit",
    counter_account_no: str = "CASH-001",
) -> list[int]:
    amount = int(amount_cents)
    if direction == "debit":
        rows = [(1, account_no, amount, 0), (2, counter_account_no, 0, amount)]
    elif direction == "credit":
        rows = [(1, account_no, 0, amount), (2, counter_account_no, amount, 0)]
    else:
        raise ValueError("direction 必须为 debit 或 credit")
    line_ids: list[int] = []
    for line_no, acct, debit, credit in rows:
        cur = conn.execute(
            "INSERT INTO journal_line "
            "(entry_id, line_no, account_no, period, debit_cents, credit_cents) "
            "VALUES (%s, %s, %s, %s, %s, %s) RETURNING line_id",
            (entry_id, line_no, acct, period, debit, credit),
        )
        line_ids.append(int(cur.fetchone()[0]))
    return line_ids


def list_journal_lines(conn, entry_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT line_id, entry_id, line_no, account_no, period, debit_cents, credit_cents "
        "FROM journal_line WHERE entry_id = %s ORDER BY line_no",
        (entry_id,),
    ).fetchall()
    return [
        {
            "line_id": int(r[0]),
            "entry_id": int(r[1]),
            "line_no": int(r[2]),
            "account_no": r[3],
            "period": r[4],
            "debit_cents": int(r[5]),
            "credit_cents": int(r[6]),
        }
        for r in rows
    ]
