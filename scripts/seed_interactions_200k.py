#!/usr/bin/env python3
"""生成 20 万条虚构互动数据（固定 seed），用于游标分页压测。

前置：数据库已 `alembic upgrade head` 建表（表由迁移链建出，本脚本只造数）。

用法：
    DATABASE_URL='postgresql+psycopg://app:app@127.0.0.1:55432/member_space_2844' \
        python scripts/seed_interactions_200k.py --count 200000 --seed 42
输出（stdout 一行 JSON）：inserted / company 分布 / 同刻组数 / benchmark_company_id。
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine, text  # noqa: E402

from app.crm.models import Interaction  # noqa: E402

TYPES = ["call", "meeting", "email", "visit", "wechat", "note"]
OWNERS = [f"user-{i:03d}" for i in range(20)]
SOURCES = ["manual", "phone", "email", "wechat", "crm-import"]
TOPICS = [
    "商务沟通", "需求澄清", "方案演示", "报价讨论", "合同条款", "售后回访",
    "产品培训", "续约洽谈", "客户投诉", "现场拜访", "线上会议", "资料发送",
]


def _summary(rng: random.Random, i: int) -> str:
    topic = rng.choice(TOPICS)
    if rng.random() < 0.05:
        return (
            f"第 {i} 次互动（{topic}）：讨论了 collaboration 细节，"
            f"客户提出 keyword 相关需求。"
        )
    return f"第 {i} 次互动（{topic}）：与客户就合作细节进行了沟通，形成纪要。"


def generate_rows(
    count: int, rng: random.Random, benchmark_company: str
) -> tuple[list[dict], dict[str, int], int]:
    """生成 count 条互动；返回 (rows, company_counter, same_time_groups)。"""
    base = datetime(2025, 1, 1, tzinfo=timezone.utc)
    rows: list[dict] = []
    company_counter: dict[str, int] = {}
    same_time_groups = 0
    prev_occurred_at: datetime | None = None

    for i in range(count):
        # 15% 概率落到 benchmark 公司，其余均匀散到 company-001..company-099
        if rng.random() < 0.15:
            company_id = benchmark_company
        else:
            company_id = f"company-{rng.randrange(1, 100):03d}"
        company_counter[company_id] = company_counter.get(company_id, 0) + 1

        # 3% 概率与上一条同刻（制造 (occurred_at, id) 键集分页的同刻场景）
        if prev_occurred_at is not None and rng.random() < 0.03:
            occurred_at = prev_occurred_at
            same_time_groups += 1
        else:
            occurred_at = base + timedelta(seconds=rng.randrange(0, 365 * 24 * 3600))
        prev_occurred_at = occurred_at

        has_action = rng.random() < 0.3
        has_contact = rng.random() < 0.8
        has_lead = rng.random() < 0.2
        has_opp = rng.random() < 0.2

        rows.append(
            {
                "id": str(uuid.uuid4()),
                "org_id": "org-001",
                "site_id": "site-001",
                "company_id": company_id,
                "contact_id": (
                    f"contact-{rng.randrange(1, 2000):04d}" if has_contact else None
                ),
                "contact_name": (
                    f"联系人{rng.randrange(1, 2000):04d}" if has_contact else None
                ),
                "type": rng.choice(TYPES),
                "occurred_at": occurred_at,
                "duration_minutes": rng.randrange(5, 120),
                "summary": _summary(rng, i),
                "next_action": f"待跟进：{rng.choice(TOPICS)}" if has_action else None,
                "next_action_due": (
                    base + timedelta(days=rng.randrange(1, 400)) if has_action else None
                ),
                "owner_user_id": rng.choice(OWNERS),
                "lead_id": f"lead-{rng.randrange(1, 5000):05d}" if has_lead else None,
                "opportunity_id": (
                    f"opp-{rng.randrange(1, 5000):05d}" if has_opp else None
                ),
                "source": rng.choice(SOURCES),
                "merged_into_id": None,
                "created_by": "seed",
                "created_at": datetime.now(timezone.utc),
                "updated_at": datetime.now(timezone.utc),
                "deleted_at": None,
            }
        )
    return rows, company_counter, same_time_groups


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=200000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--benchmark-company", default="benchmark-company")
    parser.add_argument("--batch-size", type=int, default=10000)
    parser.add_argument("--no-truncate", action="store_true")
    args = parser.parse_args()

    url = args.database_url or os.getenv("DATABASE_URL") or os.getenv("APP_DATABASE_URL")
    if not url:
        print("必须设置 DATABASE_URL 或 --database-url", file=sys.stderr)
        return 2

    engine = create_engine(url)
    table = Interaction.__table__

    if not args.no_truncate:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM interactions"))
            conn.execute(text("DELETE FROM contacts"))

    rng = random.Random(args.seed)
    rows, company_counter, same_time_groups = generate_rows(
        args.count, rng, args.benchmark_company
    )

    with engine.begin() as conn:
        for start in range(0, len(rows), args.batch_size):
            conn.execute(table.insert(), rows[start : start + args.batch_size])

    benchmark_rows = company_counter.get(args.benchmark_company, 0)
    others = [v for k, v in company_counter.items() if k != args.benchmark_company]
    result = {
        "inserted": len(rows),
        "company_count": len(company_counter),
        "benchmark_company_id": args.benchmark_company,
        "benchmark_company_rows": benchmark_rows,
        "other_company_min": min(others) if others else 0,
        "other_company_max": max(others) if others else 0,
        "other_company_avg": round(sum(others) / len(others), 1) if others else 0,
        "same_time_groups": same_time_groups,
        "seed": args.seed,
    }
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
