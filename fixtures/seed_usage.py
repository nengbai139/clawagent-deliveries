"""生成虚构种子数据 fixtures/usage_events.json。

数据全部虚构（租户 / 用户 / 邮箱均为 example.test 域），可重复生成、逐字节一致：
1200 条唯一事件 + 末尾 3 条重复事件（同 (tenant_id, event_id) 但 quantity 不同，
验证「重复计 0 次、先到先得」）。
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = REPO_ROOT / "fixtures" / "usage_events.json"

TENANTS = [
    {"id": "t-001", "name": "Acme Cloud（虚构）", "status": "active"},
    {"id": "t-002", "name": "Globex Data（虚构）", "status": "active"},
    {"id": "t-003", "name": "Initech SaaS（虚构）", "status": "active"},
]

PLANS = [
    {"id": "p-001", "tenant_id": "t-001", "code": "api-call", "unit_price": "0.0125", "currency": "USD"},
    {"id": "p-002", "tenant_id": "t-001", "code": "storage-gb", "unit_price": "0.3333", "currency": "USD"},
    {"id": "p-003", "tenant_id": "t-002", "code": "api-call", "unit_price": "0.0200", "currency": "USD"},
    {"id": "p-004", "tenant_id": "t-002", "code": "storage-gb", "unit_price": "0.2500", "currency": "USD"},
    {"id": "p-005", "tenant_id": "t-003", "code": "api-call", "unit_price": "0.0150", "currency": "EUR"},
    {"id": "p-006", "tenant_id": "t-003", "code": "storage-gb", "unit_price": "0.4000", "currency": "EUR"},
]

USERS = [
    {"id": "u-001", "tenant_id": "t-001", "email": "alice@acme.example.test"},
    {"id": "u-002", "tenant_id": "t-001", "email": "bob@acme.example.test"},
    {"id": "u-003", "tenant_id": "t-002", "email": "carol@globex.example.test"},
    {"id": "u-004", "tenant_id": "t-002", "email": "dave@globex.example.test"},
    {"id": "u-005", "tenant_id": "t-003", "email": "erin@initech.example.test"},
    {"id": "u-006", "tenant_id": "t-003", "email": "frank@initech.example.test"},
]

PLAN_BY_TENANT = {(p["tenant_id"], p["code"]): p for p in PLANS}
USERS_BY_TENANT = {t["id"]: [u for u in USERS if u["tenant_id"] == t["id"]] for t in TENANTS}


def _event(index: int) -> dict:
    tenant = TENANTS[index % len(TENANTS)]
    tenant_id = tenant["id"]
    plan_codes = ["api-call", "storage-gb"]
    plan_code = plan_codes[(index // len(TENANTS)) % 2]
    plans = sorted([p for p in PLANS if p["tenant_id"] == tenant_id], key=lambda p: p["id"])
    plan = next(p for p in plans if p["code"] == plan_code)
    users = USERS_BY_TENANT[tenant_id]
    quantity = (index % 9) + 1
    if plan_code == "storage-gb" and index % 5 == 0:
        quantity = "2.5"  # 触发 4 位小数四舍五入（0.3333 * 2.5 = 0.83325 -> 0.8333）
    event_id = f"evt-{index + 1:06d}"
    day = (index % 28) + 1
    hour = index % 24
    minute = (index * 7) % 60
    return {
        "tenant_id": tenant_id,
        "event_id": event_id,
        "user_id": users[index % len(users)]["id"],
        "plan_code": PLAN_BY_TENANT[(tenant_id, plan_code)]["code"],
        "quantity": quantity,
        "occurred_at": f"2026-01-{day:02d}T{hour:02d}:{minute:02d}:00+00:00",
    }


def build_seed(unique_count: int = 1200, duplicate_count: int = 3) -> dict:
    events = [_event(i) for i in range(unique_count)]
    for offset in range(duplicate_count):
        base = _event(offset * (unique_count // duplicate_count))
        duplicate = dict(base)
        duplicate["quantity"] = 999  # 与首条不同 ⇒ 必须被丢弃，不能重复计费
        events.append(duplicate)
    return {
        "tenants": TENANTS,
        "plans": PLANS,
        "users": USERS,
        "usage_events": events,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--unique", type=int, default=1200)
    parser.add_argument("--duplicates", type=int, default=3)
    args = parser.parse_args()
    seed = build_seed(args.unique, args.duplicates)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(seed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out.name}: {len(seed['usage_events'])} events ({args.unique} unique + {args.duplicates} duplicates)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
