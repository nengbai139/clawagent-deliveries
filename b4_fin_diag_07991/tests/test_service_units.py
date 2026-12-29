"""参考解核心服务的轻量集成测试（供变异测试逐个变异体执行）。"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

import psycopg2
import pytest

B4_ROOT = Path(__file__).resolve().parent.parent
if str(B4_ROOT) not in sys.path:
    sys.path.insert(0, str(B4_ROOT))
if str(B4_ROOT / "workspace") not in sys.path:
    sys.path.insert(0, str(B4_ROOT / "workspace"))

import config  # noqa: E402
from scripts.pg_local import ensure_cluster  # noqa: E402
from verifier.run import (  # noqa: E402
    create_fresh_database,
    drop_database,
    load_module,
    prepare_workspace,
)

DRIFT_SQL = """
SELECT ab.account_id,
       ab.balance_cents - (
           ab.opening_balance_cents + COALESCE(SUM(
               CASE WHEN le.entry_type = 'credit' THEN le.amount_cents
                    ELSE -le.amount_cents END
           ), 0)
       ) AS drift
FROM account_balance ab
LEFT JOIN ledger_entry le ON le.account_id = ab.account_id
GROUP BY ab.account_id, ab.opening_balance_cents, ab.balance_cents
HAVING ab.balance_cents <> (
    ab.opening_balance_cents + COALESCE(SUM(
        CASE WHEN le.entry_type = 'credit' THEN le.amount_cents
             ELSE -le.amount_cents END
    ), 0)
)
ORDER BY ab.account_id
"""


def drift_rows(conn) -> list[tuple[str, int]]:
    with conn.cursor() as cur:
        cur.execute(DRIFT_SQL)
        return [(row[0], int(row[1])) for row in cur.fetchall()]


@pytest.fixture()
def env():
    ensure_cluster()
    override = os.environ.get("B4_TEST_WORKSPACE_DIR", "")
    if override:
        workspace_dir = Path(override)
        owns_workspace = False
    else:
        workspace_dir = prepare_workspace("reference")
        owns_workspace = True
    settings = config.load_settings()
    dbname, url = create_fresh_database(settings, "unit")
    conn = psycopg2.connect(url)
    try:
        db_module = load_module(workspace_dir, "db")
        db_module.apply_migrations(conn, workspace_dir / "migrations", "up")
    finally:
        conn.close()
    service = load_module(workspace_dir, "ledger_service")
    settlement = load_module(workspace_dir, "settlement")
    yield SimpleNamespace(
        workspace=workspace_dir,
        url=url,
        settings=settings,
        service=service,
        settlement=settlement,
    )
    drop_database(settings, dbname)
    if owns_workspace:
        shutil.rmtree(workspace_dir.parent, ignore_errors=True)


def test_list_statement_returns_joined_rows_in_desc_order(env):
    conn = psycopg2.connect(env.url)
    try:
        rows = env.service.list_statement(
            conn,
            "ACC-1001",
            "2026-09-01T00:00:00+00:00",
            "2027-01-01T00:00:00+00:00",
            5,
        )
        assert len(rows) == 5
        assert all(row["account_name"] == "清算户-华东-01" for row in rows)
        posted = [row["posted_at"] for row in rows]
        assert posted == sorted(posted, reverse=True)
    finally:
        conn.close()


def test_transfer_moves_balance_and_writes_two_entries(env):
    conn = psycopg2.connect(env.url)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT balance_cents FROM account_balance WHERE account_id = 'ACC-1002'")
            from_before = cur.fetchone()[0]
            cur.execute("SELECT balance_cents FROM account_balance WHERE account_id = 'ACC-1003'")
            to_before = cur.fetchone()[0]
        conn.commit()
        env.service.transfer(conn, "ACC-1002", "ACC-1003", 1234, memo="unit-transfer")
        with conn.cursor() as cur:
            cur.execute("SELECT balance_cents FROM account_balance WHERE account_id = 'ACC-1002'")
            from_after = cur.fetchone()[0]
            cur.execute("SELECT balance_cents FROM account_balance WHERE account_id = 'ACC-1003'")
            to_after = cur.fetchone()[0]
            cur.execute(
                "SELECT entry_type, amount_cents FROM ledger_entry WHERE memo = 'unit-transfer' ORDER BY entry_type"
            )
            entries = cur.fetchall()
        conn.commit()
        assert from_after == from_before - 1234
        assert to_after == to_before + 1234
        assert entries == [("credit", 1234), ("debit", 1234)]
        assert drift_rows(conn) == []
    finally:
        conn.close()


def test_transfer_rejects_invalid_arguments(env):
    conn = psycopg2.connect(env.url)
    try:
        with pytest.raises(env.service.InvalidTransfer):
            env.service.transfer(conn, "ACC-1002", "ACC-1002", 100)
        with pytest.raises(env.service.InvalidTransfer):
            env.service.transfer(conn, "ACC-1002", "ACC-1003", 0)
    finally:
        conn.close()


def test_reconcile_batches_repairs_half_commit_atomically(env):
    conn = psycopg2.connect(env.url)
    try:
        assert drift_rows(conn) == []
        summary = env.settlement.simulate_crash_mid_batch(
            conn,
            "BATCH-MUT-CRASH",
            "ACC-1005",
            "ACC-1006",
            total_cents=50000,
            committed_cents=30000,
        )
        conn.commit()
        assert summary["phantom_cents"] == 20000
        assert len(drift_rows(conn)) > 0

        repaired = env.service.reconcile_batches(conn)
        conn.commit()
        assert repaired == 1
        assert drift_rows(conn) == []
        with conn.cursor() as cur:
            cur.execute("SELECT status FROM settlement_batch WHERE batch_id = 'BATCH-MUT-CRASH'")
            assert cur.fetchone()[0] == "failed"
            cur.execute("SELECT COUNT(*) FROM ledger_entry WHERE batch_id = 'BATCH-MUT-CRASH'")
            assert cur.fetchone()[0] == 0
            cur.execute(
                "SELECT COUNT(*) FROM settlement_repair_log WHERE batch_id = 'BATCH-MUT-CRASH'"
            )
            assert cur.fetchone()[0] == 1
        conn.commit()
    finally:
        conn.close()
