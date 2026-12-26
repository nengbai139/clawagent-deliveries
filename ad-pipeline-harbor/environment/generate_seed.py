#!/usr/bin/env python3
"""生成确定性的虚构广告投放种子数据（不依赖任何外部数据源）。

用法:
    python3 environment/generate_seed.py [--out PATH] [--seed 20261226]
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

DEFAULT_SEED = 20261226

ADVERTISERS = [
    {"advertiser_id": "adv-001", "name": "星火饮品（虚构）", "created_at": "2026-11-20T00:00:00Z"},
    {"advertiser_id": "adv-002", "name": "云杉家居（虚构）", "created_at": "2026-11-21T00:00:00Z"},
    {"advertiser_id": "adv-003", "name": "青禾教育（虚构）", "created_at": "2026-11-22T00:00:00Z"},
]

CAMPAIGNS = [
    {"campaign_id": "cmp-001", "advertiser_id": "adv-001", "name": "冬季热饮拉新", "channel": "feed", "status": "active", "daily_budget_cents": 50000},
    {"campaign_id": "cmp-002", "advertiser_id": "adv-001", "name": "品牌词搜索防守", "channel": "search", "status": "active", "daily_budget_cents": 30000},
    {"campaign_id": "cmp-003", "advertiser_id": "adv-002", "name": "旧款清仓视频", "channel": "video", "status": "paused", "daily_budget_cents": 80000},
    {"campaign_id": "cmp-004", "advertiser_id": "adv-002", "name": "新品家居种草", "channel": "feed", "status": "active", "daily_budget_cents": 40000},
    {"campaign_id": "cmp-005", "advertiser_id": "adv-003", "name": "寒假课程搜索", "channel": "search", "status": "active", "daily_budget_cents": 25000},
    {"campaign_id": "cmp-006", "advertiser_id": "adv-003", "name": "公开课视频投放", "channel": "video", "status": "active", "daily_budget_cents": 60000},
]

IMPRESSIONS_PER_CAMPAIGN = 10


def generate_seed(seed: int = DEFAULT_SEED) -> dict:
    rng = random.Random(seed)
    impressions = []
    seq = 0
    for campaign in CAMPAIGNS:
        cid = campaign["campaign_id"]
        for _ in range(IMPRESSIONS_PER_CAMPAIGN):
            seq += 1
            day = rng.randint(1, 5)
            hour = rng.randint(0, 23)
            minute = rng.randint(0, 59)
            second = rng.randint(0, 59)
            clicks = rng.randint(0, 20)
            # cmp-003 固定 0 转化，用于验证 cpa_cents 为 None 的口径。
            conversions = 0 if cid == "cmp-003" else rng.randint(0, 4)
            impressions.append(
                {
                    "impression_id": f"imp-{seq:04d}",
                    "campaign_id": cid,
                    "event_time": f"2026-12-{day:02d}T{hour:02d}:{minute:02d}:{second:02d}Z",
                    "cost_cents": rng.randrange(50, 1501, 10),
                    "clicks": clicks,
                    "conversions": conversions,
                }
            )
    return {
        "meta": {
            "fictional": True,
            "generated_for": "order-17372",
            "generator": "environment/generate_seed.py",
            "random_seed": seed,
            "note": "全部广告主、计划与曝光记录均为虚构测试数据，不含真实生产数据或个人信息。",
        },
        "advertisers": ADVERTISERS,
        "campaigns": CAMPAIGNS,
        "impressions": impressions,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", help="输出 JSON 路径；省略时写到 stdout")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = parser.parse_args()
    payload = json.dumps(generate_seed(args.seed), ensure_ascii=False, indent=2) + "\n"
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(payload, encoding="utf-8")
    else:
        print(payload, end="")


if __name__ == "__main__":
    main()
