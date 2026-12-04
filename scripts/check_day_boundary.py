#!/usr/bin/env python3
"""独立复核脚本（**不依赖仓库里的测试**）：按复核给的场景，走真实接口走一遍。

复核原话：
  「某报备方北京时间 12 月 1 日提交了 20 个单；12 月 2 日 00:30 提交当天的
    第 1 个单，会被返回 429，要到 08:00 之后才恢复。」

⇒ 本脚本把这一段原样跑一遍，并把每一步的**真实 HTTP 响应**打出来。
运行：APP_DATABASE_URL=... python3 check_day_boundary.py
"""

from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone

# ⚠️ **仓库根要在 sys.path 上**（脚本放在 scripts/ 下 ⇒ 只加脚本目录会 import 不到 app）
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import fakeredis
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.db import build_engine
from app.iam.auth.tokens import issue_access_token
from app.main import create_app
from app.ref import service as ref_service
from tests.fakes.fake_qr_provider import FakeProvider

BJ = timezone(timedelta(hours=8))
URL = os.environ["APP_DATABASE_URL"]

settings = Settings(
    app_env="test",
    database_url=URL,
    redis_url="redis://unused",
    token_secret="verify-secret",
    token_ttl_seconds=3600,
    qr_state_ttl_seconds=300,
    qr_bind_ticket_ttl_seconds=300,
    qr_login_skip_totp=True,
    qr_redirect_allowlist=("https://portal.example.test/iam/qr/callback",),
)
engine = build_engine(URL)
app = create_app(
    settings=settings,
    engine=engine,
    redis_client=fakeredis.FakeRedis(decode_responses=True),
    providers=[FakeProvider("fake")],
)
client = TestClient(app)


def clean_tables() -> None:
    """**每次跑之前清空业务表**（否则上一轮的行会把额度用掉 ⇒ 脚本不可重复跑）。"""
    from sqlalchemy import text

    from app.core.db import Base

    names = ", ".join(f'"{t.name}"' for t in reversed(Base.metadata.sorted_tables))
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))


clean_tables()

token = issue_access_token(
    employee_id="chan-001",
    org_id="org-001",
    amr="pwd",
    secret=settings.token_secret,
    ttl_seconds=3600,
    extra_claims={"reporter_type": "channel"},
)
AUTH = {"Authorization": f"Bearer {token}"}


def payload(name: str) -> dict:
    return {
        "customer_name": name,
        "customer_uscc": None,
        "contact_name": "联系人（虚构）",
        "contact_mobile": "13800001234",
        "intended_product": "年卡会员",
        "remark": "备注（虚构）",
    }


def freeze(moment: datetime) -> None:
    """把 service 的「当前时刻」钉住（落库的 submitted_at 就是它）。"""
    ref_service.utcnow = lambda: moment


def bj(moment_utc: datetime) -> str:
    return moment_utc.astimezone(BJ).strftime("%m-%d %H:%M:%S")


failures: list[str] = []


def check(label: str, got, want) -> None:
    ok = got == want
    print(f"  {'✅' if ok else '❌'} {label}：得到 {got}，期望 {want}")
    if not ok:
        failures.append(label)


print("=== 0) 报备日起点（day_start）四个关键时刻 ===")
for utc_moment in (
    datetime(2026, 11, 30, 16, 30, tzinfo=timezone.utc),  # 北京 12-01 00:30
    datetime(2026, 11, 30, 23, 59, tzinfo=timezone.utc),  # 北京 12-01 07:59
    datetime(2026, 12, 1, 15, 59, tzinfo=timezone.utc),   # 北京 12-01 23:59
    datetime(2026, 12, 1, 16, 0, tzinfo=timezone.utc),   # 北京 12-02 00:00
):
    start = ref_service.day_start(utc_moment, 8)
    print(f"  now 北京 {bj(utc_moment)} ⇒ 报备日起点 北京 {bj(start)}（UTC {start.isoformat()}）")

print()
print("=== 1) 前一个北京日（12-01 12:00）提交满 20 单 ===")
freeze(datetime(2026, 11, 30, 4, 0, tzinfo=timezone.utc))
codes = []
for i in range(20):
    r = client.post("/api/ref/reports", json=payload(f"虚构企业{i:02d}（杭州）"), headers=AUTH)
    codes.append(r.status_code)
check("前 20 单全部 201", set(codes), {201})
print(f"     （第 21 单此刻会是什么？）", end=" ")
r21 = client.post("/api/ref/reports", json=payload("虚构企业第21（杭州）"), headers=AUTH)
print(r21.status_code, r21.json().get("code"))

print()
print("=== 2) 复核给的场景：北京时间 12-02 00:30 提交当天的第 1 单 ⇒ 必须成功 ===")
freeze(datetime(2026, 11, 30, 16, 30, tzinfo=timezone.utc))
r = client.post("/api/ref/reports", json=payload("虚构企业甲（杭州）"), headers=AUTH)
check("北京 12-02 00:30 提交 ⇒ 201（不是 429）", r.status_code, 201)
print(f"     响应：{r.status_code} {r.json().get('status')} / {r.json().get('reason_code')}")

print()
print("=== 3) 北京时间 12-02 07:59 再提交一单 ⇒ 必须成功 ===")
freeze(datetime(2026, 11, 30, 23, 59, tzinfo=timezone.utc))
r = client.post("/api/ref/reports", json=payload("虚构企业乙（杭州）"), headers=AUTH)
check("北京 12-02 07:59 提交 ⇒ 201（不是 429）", r.status_code, 201)

print()
print("=== 4) 把北京时间 12-02 这一天填到 20 单 ===")
freeze(datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc))  # 北京 12-02 16:00
codes = []
for i in range(18):
    r = client.post("/api/ref/reports", json=payload(f"虚构企业填{i:02d}（杭州）"), headers=AUTH)
    codes.append(r.status_code)
check("再提交 18 单全部 201", set(codes), {201})

print()
print("=== 5) 同一个北京日的第 21 单 ⇒ 必须 429 ===")
r = client.post("/api/ref/reports", json=payload("虚构企业第21（杭州）"), headers=AUTH)
check("北京 12-02 12:00 提交 ⇒ 429", r.status_code, 429)
print(f"     响应：{r.status_code} {r.json().get('code')} — {r.json().get('message')}")

print()
print("=== 6) 北京时间 12-02 23:59 ⇒ 仍属同一天 ⇒ 429 ===")
freeze(datetime(2026, 12, 1, 15, 59, tzinfo=timezone.utc))
r = client.post("/api/ref/reports", json=payload("虚构企业深夜（杭州）"), headers=AUTH)
check("北京 12-02 23:59 提交 ⇒ 429", r.status_code, 429)

print()
print("=== 7) 北京时间 12-03 00:00 ⇒ 换日 ⇒ 当天第 1 单 ⇒ 201 ===")
freeze(datetime(2026, 12, 1, 16, 0, tzinfo=timezone.utc))
r = client.post("/api/ref/reports", json=payload("虚构企业次日（杭州）"), headers=AUTH)
check("北京 12-03 00:00 提交 ⇒ 201", r.status_code, 201)

print()
if failures:
    print(f"❌ {len(failures)} 项不符合：{failures}")
    sys.exit(1)
print("✅ 全部符合复核要求（北京时间 00:00 真正换日；同一天内第 21 单仍 429）")
