#!/usr/bin/env python3
"""Deterministic fictional seed data for the fraud-maintenance task.

All users, transactions and rules are synthetic.  Running this script with the
same ``--seed`` against the same migrated database always produces identical
rows (and therefore identical ``p95_amount_cents``).

Usage:
    python env/seed.py --db fraud.db --seed 202608122
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import random
import sqlite3
import sys

DEFAULT_SEED = 202608122
BASE_TIME = dt.datetime(2026, 1, 1, 0, 0, 0, tzinfo=dt.timezone.utc)
CHANNELS = ("card", "wallet", "transfer", "card_intl", "legacy")

RULES = (
    # rule_id, name, channel, min_amount_cents, max_amount_cents,
    # risk_weight, active, version
    ("R001", "大额交易", "*", 100000, 9223372036854775807, 25, 1, 1),
    ("R002", "极高额交易", "*", 500000, 9223372036854775807, 40, 1, 1),
    ("R003", "跨境卡通道", "card_intl", 0, 9223372036854775807, 20, 1, 1),
    ("R004", "钱包小额", "wallet", 0, 50000, 5, 1, 1),
    ("R005", "已停用旧渠道", "legacy", 0, 9223372036854775807, 30, 0, 1),
    ("R006", "高额转账", "transfer", 200000, 9223372036854775807, 35, 1, 1),
    ("R007", "中额消费", "*", 50000, 100000, 10, 1, 1),
    ("R008", "卡片风险区间", "card", 10000, 200000, 15, 1, 1),
)


def iso(moment: dt.datetime) -> str:
    return moment.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def percentile(sorted_values: list[int], ratio: float) -> int:
    if not sorted_values:
        return 0
    index = max(0, min(len(sorted_values) - 1, math.ceil(ratio * len(sorted_values)) - 1))
    return sorted_values[index]


def build_dataset(seed: int = DEFAULT_SEED, user_count: int = 40, txn_count: int = 400):
    rng = random.Random(seed)
    now = iso(BASE_TIME)
    users = [
        (uid, f"user_{uid:04d}", rng.choice(("low", "low", "medium", "high")), now)
        for uid in range(1, user_count + 1)
    ]

    # amounts span small (<50k), medium, large (1k-5k yuan) and extreme (>=5k yuan)
    buckets = (0, 100, 1000, 3000, 20000, 50000, 100000, 200000, 500000, 900000)
    transactions = []
    for i in range(1, txn_count + 1):
        txn_id = f"TXN-{i:05d}"
        user_id = rng.randint(1, user_count)
        amount = rng.choice(buckets) + rng.randint(0, 99999)
        if rng.random() < 0.08:
            amount += 500000
        channel = rng.choice(CHANNELS)
        merchant_id = f"M-{rng.randint(1, 20):03d}"
        device_id = f"D-{rng.randint(1, 15):03d}"
        ip_address = f"10.{rng.randint(0, 255)}.{rng.randint(0, 255)}.{rng.randint(1, 254)}"
        status = rng.choices(("approved", "rejected", "pending"), weights=(80, 16, 4))[0]
        created = BASE_TIME - dt.timedelta(seconds=rng.randint(0, 72 * 3600))
        transactions.append(
            (txn_id, user_id, amount, channel, merchant_id, device_id, ip_address, status, iso(created))
        )

    rules = [
        (rid, name, channel, lo, hi, weight, active, version, now)
        for rid, name, channel, lo, hi, weight, active, version in RULES
    ]
    return users, rules, transactions


def seed_database(db_path: str, seed: int = DEFAULT_SEED, user_count: int = 40, txn_count: int = 400) -> dict:
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        required = {"users", "transactions", "rules"}
        missing = sorted(required - tables)
        if missing:
            raise SystemExit(
                f"missing tables {missing}; run env/migrations/001_init.up.sql and "
                "002_add_audit.up.sql first (or execute env/migrations in order)"
            )

        users, rules, transactions = build_dataset(seed, user_count, txn_count)
        with conn:
            if "audit_logs" in tables:
                conn.execute("DELETE FROM audit_logs")
            conn.execute("DELETE FROM transactions")
            conn.execute("DELETE FROM rules")
            conn.execute("DELETE FROM users")
            conn.executemany("INSERT INTO users VALUES (?, ?, ?, ?)", users)
            conn.executemany(
                "INSERT INTO rules (rule_id, rule_name, channel, min_amount_cents, "
                "max_amount_cents, risk_weight, active, version, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                rules,
            )
            conn.executemany(
                "INSERT INTO transactions (txn_id, user_id, amount_cents, channel, merchant_id, "
                "device_id, ip_address, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                transactions,
            )
        amounts = sorted(row[2] for row in transactions)
        pending = sum(1 for row in transactions if row[7] == "pending")
        return {
            "db": db_path,
            "seed": seed,
            "users": len(users),
            "rules": len(rules),
            "active_rules": sum(1 for r in rules if r[6] == 1),
            "transactions": len(transactions),
            "pending_transactions": pending,
            "p95_amount_cents": percentile(amounts, 0.95),
            "p95_method": "sorted[ceil(0.95*n)-1]",
        }
    finally:
        conn.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default="fraud.db", help="path to migrated SQLite database")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--users", type=int, default=40)
    parser.add_argument("--transactions", type=int, default=400)
    args = parser.parse_args(argv)
    summary = seed_database(args.db, args.seed, args.users, args.transactions)
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
