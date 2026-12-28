#!/usr/bin/env python3
"""虚构种子数据注入（财务中台·可观测性建设）。

- 所有账号、金额、批次号均为虚构，不含真实生产数据或个人隐私。
- 固定随机种子 SEED 保证每次注入的跨期错账行与重复 batch_id 集合完全一致。
- 幂等：每次执行先 TRUNCATE 两张表再写入，适合反复拉起环境。

使用方式：
    FINOBS_DATABASE_URL='postgresql://finobs:finobs@127.0.0.1:55432/finobs' \
        python seed.py
"""

from __future__ import annotations

import json
import os
import random
import sys
from datetime import datetime, timezone

import psycopg

SEED = 20260812
DEFAULT_DSN = "postgresql://finobs:finobs@127.0.0.1:55432/finobs"


def _utc(year: int, month: int, day: int, hour: int = 9) -> datetime:
    return datetime(year, month, day, hour, 0, 0, tzinfo=timezone.utc)


def build_history_rows() -> list[dict]:
    """ledger_entry 中预置的合法历史批次。"""
    return [
        {
            "batch_id": "B-HIST-202607-01",
            "account_no": "ACCT-0901",
            "amount_cents": 450000,
            "period": "2026-07",
            "created_at": _utc(2026, 7, 5, 8),
        },
        {
            "batch_id": "B-HIST-202607-02",
            "account_no": "ACCT-0902",
            "amount_cents": 128800,
            "period": "2026-07",
            "created_at": _utc(2026, 7, 6, 8),
        },
    ]


def build_raw_rows() -> tuple[list[dict], dict[str, str]]:
    """构造待对账 raw 行，返回 (rows, kind_by_batch_id)。"""
    rng = random.Random(SEED)
    rows: list[dict] = []
    kinds: dict[str, str] = {}

    # 4 个合法批次：period 与 created_at 的 UTC 月份一致
    for idx in range(1, 5):
        batch_id = f"B-20260{7 if idx <= 2 else 8}-{idx:03d}"
        month = 7 if idx <= 2 else 8
        created = _utc(2026, month, 8 + idx)
        rows.append(
            {
                "batch_id": batch_id,
                "account_no": f"ACCT-{1000 + idx}",
                "amount_cents": rng.randint(10_000, 99_999),
                "period": created.strftime("%Y-%m"),
                "created_at": created,
            }
        )
        kinds[batch_id] = "valid"

    # 3 条跨期错账：period 与 created_at 所属 UTC 月份不一致
    cross_specs = [
        ("B-202608-X01", _utc(2026, 8, 3, 10), "2026-07"),
        ("B-202608-X02", _utc(2026, 8, 4, 10), "2026-06"),
        ("B-202609-X03", _utc(2026, 9, 1, 10), "2026-08"),
    ]
    for batch_id, created, wrong_period in cross_specs:
        rows.append(
            {
                "batch_id": batch_id,
                "account_no": f"ACCT-{2000 + len(rows)}",
                "amount_cents": rng.randint(10_000, 99_999),
                "period": wrong_period,
                "created_at": created,
            }
        )
        kinds[batch_id] = "cross_period"

    # 2 个重复批次：每个 batch_id 在 raw 中出现 2 次（账号/金额不同）
    for idx in (1, 2):
        batch_id = f"B-202608-D{idx:02d}"
        created = _utc(2026, 8, 14 + idx, 11)
        for line in (1, 2):
            rows.append(
                {
                    "batch_id": batch_id,
                    "account_no": f"ACCT-{3000 + idx * 10 + line}",
                    "amount_cents": rng.randint(10_000, 99_999),
                    "period": "2026-08",
                    "created_at": created,
                }
            )
        kinds[batch_id] = "duplicate_batch"

    return rows, kinds


def seed(dsn: str | None = None) -> dict:
    raw_rows, _kinds = build_raw_rows()
    history_rows = build_history_rows()
    dsn = dsn or os.environ.get("FINOBS_DATABASE_URL", DEFAULT_DSN)
    with psycopg.connect(dsn) as conn:
        conn.execute("TRUNCATE TABLE ledger_raw RESTART IDENTITY")
        conn.execute("TRUNCATE TABLE ledger_entry RESTART IDENTITY")
        with conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO ledger_entry
                    (batch_id, account_no, amount_cents, period, created_at)
                VALUES (%(batch_id)s, %(account_no)s, %(amount_cents)s,
                        %(period)s, %(created_at)s)
                """,
                history_rows,
            )
            cur.executemany(
                """
                INSERT INTO ledger_raw
                    (batch_id, account_no, amount_cents, period, created_at)
                VALUES (%(batch_id)s, %(account_no)s, %(amount_cents)s,
                        %(period)s, %(created_at)s)
                """,
                raw_rows,
            )
        conn.commit()
    return {
        "seed": SEED,
        "raw_rows": len(raw_rows),
        "raw_batches": len({row["batch_id"] for row in raw_rows}),
        "valid_batches": 4,
        "cross_period_batches": 3,
        "duplicate_batches": 2,
        "duplicate_rows": 4,
        "entry_rows_preloaded": len(history_rows),
    }


def main() -> int:
    summary = seed()
    print(json.dumps(summary, sort_keys=True))
    if summary["raw_rows"] != 11 or summary["duplicate_batches"] != 2:
        print("seed invariant violated", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
