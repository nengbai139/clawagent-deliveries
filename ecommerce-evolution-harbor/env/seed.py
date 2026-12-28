#!/usr/bin/env python3
"""虚构种子数据生成器（不依赖任何真实订单/用户/凭证）。

用法：
    python env/seed.py --round 1 --db local_ecommerce.db
    python env/seed.py --round 3 --db postgresql://harbor:harbor_local_dev_pw@localhost:55432/ecommerce

所有值由固定种子 `17111 * 10 + round` 的 PRNG 生成；订单号/商品号均带 `FICT-` 前缀，
时间固定为 2026-01 的 UTC 时间戳，重复执行幂等（ON CONFLICT DO NOTHING）。
"""

from __future__ import annotations

import argparse
import random
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

SEED_BASE = 17111
BASE_TIME = datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
STATUSES = ("pending", "paid", "shipped", "cancelled")
SKUS = ("FICT-SKU-001", "FICT-SKU-002", "FICT-SKU-003", "FICT-SKU-004")


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _is_postgres(target: str) -> bool:
    return target.startswith(("postgresql://", "postgres://"))


def _connect(target: str):
    if _is_postgres(target):
        import psycopg  # 仅在 PostgreSQL DSN 时需要

        return psycopg.connect(target, autocommit=True), "postgresql"
    path = target[len("sqlite:///") :] if target.startswith("sqlite:///") else target
    conn = sqlite3.connect(path, timeout=30, isolation_level=None)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 30000")
    return conn, "sqlite"


def _tables(conn, kind: str) -> set[str]:
    if kind == "postgresql":
        rows = conn.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = current_schema()"
        ).fetchall()
        return {str(row[0]) for row in rows}
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    return {str(row[0]) for row in rows}


def generate_orders(round_no: int) -> list[dict[str, Any]]:
    """生成确定性的虚构订单列表（字段：order_id/sku_id/qty/unit_price_cents/status/created_at）。"""
    if round_no not in (1, 2, 3):
        raise ValueError(f"round must be 1, 2 or 3, got {round_no!r}")
    rng = random.Random(SEED_BASE * 10 + round_no)
    count = {1: 6, 2: 8, 3: 10}[round_no]
    orders: list[dict[str, Any]] = []
    for index in range(1, count + 1):
        created = BASE_TIME + timedelta(minutes=rng.randint(0, 720) + index)
        orders.append(
            {
                "order_id": f"FICT-R{round_no}-{index:04d}",
                "sku_id": rng.choice(SKUS),
                "qty": rng.randint(1, 5),
                "unit_price_cents": rng.randint(500, 50000),
                "status": rng.choice(("pending", "paid")),
                "created_at": _iso(created),
            }
        )
    return orders


def seed(round_no: int, target: str) -> dict[str, int]:
    """把指定轮次的虚构数据写入已迁移的数据库，返回写入计数。"""
    orders = generate_orders(round_no)
    conn, kind = _connect(target)
    ph = "%s" if kind == "postgresql" else "?"

    def q(query: str) -> str:
        return query.replace("?", ph)

    counts = {"orders": 0, "order_events": 0, "sku_inventory": 0}
    try:
        tables = _tables(conn, kind)
        conn.execute("BEGIN IMMEDIATE" if kind == "sqlite" else "BEGIN")
        try:
            for order in orders:
                cur = conn.execute(
                    q(
                        "INSERT INTO orders "
                        "(order_id, sku_id, qty, unit_price_cents, status, created_at) "
                        "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (order_id) DO NOTHING"
                    ),
                    (
                        order["order_id"],
                        order["sku_id"],
                        order["qty"],
                        order["unit_price_cents"],
                        order["status"],
                        order["created_at"],
                    ),
                )
                counts["orders"] += max(cur.rowcount, 0)
            if round_no >= 2 and "order_events" in tables:
                for order in orders:
                    cur = conn.execute(
                        q(
                            "INSERT INTO order_events "
                            "(order_id, event_seq, from_status, to_status, actor, occurred_at) "
                            "VALUES (?, 1, NULL, ?, 'seed', ?) "
                            "ON CONFLICT (order_id, event_seq) DO NOTHING"
                        ),
                        (order["order_id"], order["status"], order["created_at"]),
                    )
                    counts["order_events"] += max(cur.rowcount, 0)
            if round_no >= 3 and "sku_inventory" in tables:
                rng = random.Random(SEED_BASE * 10 + round_no + 99)
                for sku_id in SKUS:
                    available = rng.randint(20, 120)
                    cur = conn.execute(
                        q(
                            "INSERT INTO sku_inventory "
                            "(sku_id, available_qty, reserved_qty, updated_at) "
                            "VALUES (?, ?, 0, ?) ON CONFLICT (sku_id) DO NOTHING"
                        ),
                        (sku_id, available, _iso(BASE_TIME)),
                    )
                    counts["sku_inventory"] += max(cur.rowcount, 0)
            conn.execute("COMMIT")
        except BaseException:
            conn.execute("ROLLBACK")
            raise
    finally:
        conn.close()
    return counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="虚构电商交易种子数据生成器")
    parser.add_argument("--round", type=int, choices=(1, 2, 3), required=True, dest="round_no")
    parser.add_argument(
        "--db",
        default="local_ecommerce.db",
        help="SQLite 文件路径（默认 local_ecommerce.db）或 postgresql:// DSN",
    )
    args = parser.parse_args(argv)
    counts = seed(args.round_no, args.db)
    print(f"seeded round={args.round_no} db={args.db} counts={counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
