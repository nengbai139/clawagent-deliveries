"""企业 360 概览的**虚构种子数据**（8 类对象 + 3 个角色员工）。

⚠️ **全是虚构数据**：企业名、人名、手机号、合同号、金额都是编出来的，
   不含任何真实个人信息或企业信息（客户要求）。

用法：
    DATABASE_URL=postgresql+psycopg://app:app@127.0.0.1:55432/member_space_crm \
        python tests/crm/seed.py --reset

输出：company_id、8 类对象的条数、固定 checksum（可复核：同一份种子 ⇒ 同一个
checksum）。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import delete, func, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.db import build_engine, build_session_factory  # noqa: E402
from app.crm.models import (  # noqa: E402
    Company,
    Contact,
    Contract,
    Interaction,
    Lead,
    Membership,
    Opportunity,
    Payment,
)
from app.iam.auth.passwords import hash_password  # noqa: E402
from app.iam.models import Employee, STATUS_ACTIVE  # noqa: E402

# ── 虚构数据常量 ───────────────────────────────────────────────────────
ORG_ID = "org-fict-001"
OTHER_ORG_ID = "org-fict-002"
SITE_ID = "site-fict-sh-001"
OTHER_SITE_ID = "site-fict-sz-002"

COMPANY_ID = "11111111-1111-4111-8111-000000000001"
CROSS_ORG_COMPANY_ID = "22222222-2222-4222-8222-000000000002"
OTHER_SITE_COMPANY_ID = "33333333-3333-4333-8333-000000000003"

SEED_PASSWORD = "fictional-pass-2935"

EMPLOYEES = (
    ("crm.demo.admin", "管理员（虚构）", "admin"),
    ("crm.demo.sales", "销售（虚构）", "sales"),
    ("crm.demo.viewer", "观察者（虚构）", "viewer"),
)


def business_tz():
    """业务时区（与 app/crm/aggregates.py 同口径，可由环境变量覆盖）。"""
    from zoneinfo import ZoneInfo

    return ZoneInfo(os.getenv("APP_CRM_OVERVIEW_BUSINESS_TZ", "Asia/Shanghai"))


def business_today() -> date:
    """业务时区的今天（口径里的 D）。"""
    return datetime.now(business_tz()).date()


def _ts(day: date, hour: int, minute: int = 0) -> datetime:
    """构造带时区的时刻（occurred_at / closed_at 用）。"""
    return datetime.combine(day, time(hour, minute), business_tz())


def seed(session: Session, today: date | None = None) -> dict:
    """写入种子数据（**幂等**：先删后插）。返回统计信息。"""
    if today is None:
        today = business_today()

    # ── 清理（只删本单种子的 id，避免误删别人的数据）──────────────────
    seeded_company_ids = [
        COMPANY_ID,
        CROSS_ORG_COMPANY_ID,
        OTHER_SITE_COMPANY_ID,
    ]
    for model in (Payment, Contract, Opportunity, Lead, Interaction, Membership, Contact):
        session.execute(delete(model).where(model.company_id.in_(seeded_company_ids)))
    session.execute(delete(Company).where(Company.id.in_(seeded_company_ids)))
    for username, _, _ in EMPLOYEES:
        session.execute(delete(Employee).where(Employee.username == username))
    session.flush()

    # ── 员工（三个角色，供权限用例切换身份）────────────────────────────
    employee_ids = {}
    for username, display_name, role in EMPLOYEES:
        employee = Employee(
            id=f"44444444-4444-4444-8444-{len(employee_ids) + 1:012d}",
            org_id=ORG_ID,
            site_id=SITE_ID,
            username=username,
            display_name=display_name,
            password_hash=hash_password(SEED_PASSWORD, iterations=1000),
            status=STATUS_ACTIVE,
            totp_enabled=False,
            role=role,
            created_by="seed",
        )
        session.add(employee)
        employee_ids[role] = employee.id
    session.flush()

    # ── 企业 ──────────────────────────────────────────────────────────
    session.add(
        Company(
            id=COMPANY_ID,
            org_id=ORG_ID,
            site_id=SITE_ID,
            name="云岭智能装备（虚构）",
            lifecycle_status="active",
            health_score=78,
            health_score_at=_ts(today - timedelta(days=3), 9, 0),
            created_by="seed",
        )
    )
    # 另一个 org 的企业（⇒ 调用者看不见 ⇒ 404）
    session.add(
        Company(
            id=CROSS_ORG_COMPANY_ID,
            org_id=OTHER_ORG_ID,
            site_id=OTHER_SITE_ID,
            name="远山物联（虚构·跨组织）",
            lifecycle_status="active",
            health_score=61,
            health_score_at=_ts(today - timedelta(days=10), 9, 0),
            created_by="seed",
        )
    )
    # 同 org、不同站点的企业（⇒ 越过站点范围 ⇒ 404）
    session.add(
        Company(
            id=OTHER_SITE_COMPANY_ID,
            org_id=ORG_ID,
            site_id=OTHER_SITE_ID,
            name="南浦材料（虚构·其他站点）",
            lifecycle_status="prospect",
            health_score=None,
            health_score_at=None,
            created_by="seed",
        )
    )

    # ── 联系人（3 个有效 + 1 个已软删）────────────────────────────────
    session.add_all(
        [
            Contact(
                id="51000000-0000-4000-8000-000000000001",
                org_id=ORG_ID,
                site_id=SITE_ID,
                company_id=COMPANY_ID,
                name="陈晓岚（虚构）",
                title="总经理",
                mobile="13800001234",
                is_primary=True,
                created_by="seed",
            ),
            Contact(
                id="51000000-0000-4000-8000-000000000002",
                org_id=ORG_ID,
                site_id=SITE_ID,
                company_id=COMPANY_ID,
                name="李工（虚构）",
                title="技术总监",
                mobile="13900005678",
                is_primary=False,
                created_by="seed",
            ),
            Contact(
                id="51000000-0000-4000-8000-000000000003",
                org_id=ORG_ID,
                site_id=SITE_ID,
                company_id=COMPANY_ID,
                name="王助理（虚构）",
                title="行政专员",
                mobile="13700009012",
                is_primary=False,
                created_by="seed",
            ),
            # 已软删 ⇒ 任何块都不该算它
            Contact(
                id="51000000-0000-4000-8000-000000000004",
                org_id=ORG_ID,
                site_id=SITE_ID,
                company_id=COMPANY_ID,
                name="已删除联系人（虚构）",
                title="顾问",
                mobile="13600009999",
                is_primary=True,
                created_by="seed",
                deleted_at=_ts(today - timedelta(days=2), 9, 0),
            ),
        ]
    )

    # ── 会籍（1 条当前有效 + 1 条历史）───────────────────────────────
    session.add_all(
        [
            Membership(
                id="52000000-0000-4000-8000-000000000001",
                org_id=ORG_ID,
                site_id=SITE_ID,
                company_id=COMPANY_ID,
                tier="premium",
                start_date=today - timedelta(days=100),
                end_date=today + timedelta(days=45),
                status="active",
                created_by="seed",
            ),
            Membership(
                id="52000000-0000-4000-8000-000000000002",
                org_id=ORG_ID,
                site_id=SITE_ID,
                company_id=COMPANY_ID,
                tier="standard",
                start_date=today - timedelta(days=400),
                end_date=today - timedelta(days=200),
                status="expired",
                created_by="seed",
            ),
        ]
    )

    # ── 互动（5 条在 90 天窗口内、1 条正好窗口外一天、2 条更早）────────
    interactions = [
        ("53000000-0000-4000-8000-000000000001", "visit", 1, 10, 0, "拜访",
         "与陈晓岚沟通年度续约意向，倾向签 premium 会籍"),
        ("53000000-0000-4000-8000-000000000002", "meeting", 5, 9, 30, "会议",
         "产业资源对接线上会议，推介两家设备厂商"),
        ("53000000-0000-4000-8000-000000000003", "call", 30, 14, 0, "电话",
         "回访设备使用情况，客户反馈良好"),
        ("53000000-0000-4000-8000-000000000004", "visit", 60, 11, 0, "拜访",
         "参观园区展厅，介绍新落地的产业配套"),
        ("53000000-0000-4000-8000-000000000005", "event", 89, 8, 0, "活动",
         "会员日活动现场交流，了解新增需求"),
        # 正好在窗口外（第 90 天）：窗口 = [D-89, D] ⇒ 不计入
        ("53000000-0000-4000-8000-000000000006", "call", 90, 12, 0, "电话",
         "窗口边界外的互动（不应计入 90 天）"),
        ("53000000-0000-4000-8000-000000000007", "call", 120, 15, 0, "电话",
         "首次接触，了解客户基本需求"),
        ("53000000-0000-4000-8000-000000000008", "email", 200, 16, 0, "邮件",
         "发送会员空间资料与入驻说明"),
    ]
    for ident, itype, days_ago, hour, minute, label, summary in interactions:
        session.add(
            Interaction(
                id=ident,
                org_id=ORG_ID,
                site_id=SITE_ID,
                company_id=COMPANY_ID,
                type=itype,
                occurred_at=_ts(today - timedelta(days=days_ago), hour, minute),
                summary=f"[{label}] {summary}",
                created_by="seed",
            )
        )

    # ── 线索（2 条开放 + 2 条已关闭 + 1 条已软删的开放）────────────────
    leads = [
        ("54000000-0000-4000-8000-000000000001", "扩产设备选型", "open", 8_000_000, None),
        ("54000000-0000-4000-8000-000000000002", "仓储自动化咨询", "open", 3_500_000, None),
        ("54000000-0000-4000-8000-000000000003", "旧需求", "won", 1_000_000, None),
        ("54000000-0000-4000-8000-000000000004", "旧需求二", "lost", 500_000, None),
        # 已软删的开放线索 ⇒ 不计入开放线索数
        ("54000000-0000-4000-8000-000000000005", "已删除线索", "open", 9_900_000,
         _ts(today - timedelta(days=1), 9, 0)),
    ]
    for ident, title, status, amount, deleted_at in leads:
        session.add(
            Lead(
                id=ident,
                org_id=ORG_ID,
                site_id=SITE_ID,
                company_id=COMPANY_ID,
                title=title,
                status=status,
                amount_fen=amount,
                created_by="seed",
                deleted_at=deleted_at,
            )
        )

    # ── 商机（2 条开放 + 1 条赢单）────────────────────────────────────
    session.add_all(
        [
            Opportunity(
                id="55000000-0000-4000-8000-000000000001",
                org_id=ORG_ID,
                site_id=SITE_ID,
                company_id=COMPANY_ID,
                name="产线智能化改造",
                stage="negotiating",
                expected_first_year_amount_fen=12_500_000,
                created_by="seed",
            ),
            Opportunity(
                id="55000000-0000-4000-8000-000000000002",
                org_id=ORG_ID,
                site_id=SITE_ID,
                company_id=COMPANY_ID,
                name="仓储扩容一期",
                stage="open",
                expected_first_year_amount_fen=3_000_000,
                created_by="seed",
            ),
            Opportunity(
                id="55000000-0000-4000-8000-000000000003",
                org_id=ORG_ID,
                site_id=SITE_ID,
                company_id=COMPANY_ID,
                name="会籍合作（已赢单）",
                stage="won",
                expected_first_year_amount_fen=8_000_000,
                closed_at=_ts(today - timedelta(days=15), 17, 0),
                created_by="seed",
            ),
        ]
    )

    # ── 合同（2 条有效 + 1 条已过期 + 1 条已软删的有效）────────────────
    contracts = [
        ("56000000-0000-4000-8000-000000000001", "HT-2025-001", "active", 30_000_000,
         today - timedelta(days=60), today + timedelta(days=30), None),
        ("56000000-0000-4000-8000-000000000002", "HT-2025-002", "active", 12_000_000,
         today - timedelta(days=10), today + timedelta(days=120), None),
        ("56000000-0000-4000-8000-000000000003", "HT-2024-009", "expired", 5_000_000,
         today - timedelta(days=400), today - timedelta(days=60), None),
        # 已软删的有效合同 ⇒ 不计入
        ("56000000-0000-4000-8000-000000000004", "HT-2025-XXX", "active", 9_900_000,
         today - timedelta(days=5), today + timedelta(days=200),
         _ts(today - timedelta(days=1), 9, 0)),
    ]
    for ident, no, status, amount, start, end, deleted_at in contracts:
        session.add(
            Contract(
                id=ident,
                org_id=ORG_ID,
                site_id=SITE_ID,
                company_id=COMPANY_ID,
                contract_no=no,
                status=status,
                amount_fen=amount,
                start_date=start,
                end_date=end,
                created_by="seed",
                deleted_at=deleted_at,
            )
        )

    # ── 付款（1 条已结 + 3 条未结，其中 1 条逾期）─────────────────────
    payments = [
        ("57000000-0000-4000-8000-000000000001", "2025Q1", "paid", 10_000_000,
         today - timedelta(days=120), _ts(today - timedelta(days=125), 9, 0)),
        ("57000000-0000-4000-8000-000000000002", "2025Q2", "unpaid", 10_000_000,
         today + timedelta(days=10), None),
        ("57000000-0000-4000-8000-000000000003", "2025Q3", "unpaid", 10_000_000,
         today - timedelta(days=5), None),
        ("57000000-0000-4000-8000-000000000004", "2025Q4", "unpaid", 5_000_000,
         today + timedelta(days=40), None),
    ]
    for ident, period, status, amount, due, paid_at in payments:
        session.add(
            Payment(
                id=ident,
                org_id=ORG_ID,
                site_id=SITE_ID,
                company_id=COMPANY_ID,
                period_no=period,
                status=status,
                amount_fen=amount,
                due_date=due,
                paid_at=paid_at,
                created_by="seed",
            )
        )

    session.commit()

    counts = {
        "companies": session.execute(
            select(func.count()).select_from(Company).where(Company.id == COMPANY_ID)
        ).scalar_one(),
        "contacts": _count(session, Contact),
        "memberships": _count(session, Membership),
        "interactions": _count(session, Interaction),
        "leads": _count(session, Lead),
        "opportunities": _count(session, Opportunity),
        "contracts": _count(session, Contract),
        "payments": _count(session, Payment),
        "employees": len(EMPLOYEES),
    }
    checksum = _checksum(session)
    return {
        "company_id": COMPANY_ID,
        "org_id": ORG_ID,
        "site_id": SITE_ID,
        "cross_org_company_id": CROSS_ORG_COMPANY_ID,
        "other_site_company_id": OTHER_SITE_COMPANY_ID,
        "counts": counts,
        "checksum": checksum,
    }


def _count(session: Session, model) -> int:
    return int(
        session.execute(
            select(func.count())
            .select_from(model)
            .where(model.company_id == COMPANY_ID, model.deleted_at.is_(None))
        ).scalar_one()
    )


def _checksum(session: Session) -> str:
    """对种子的 id + 条数取 sha256（复核用：同一份种子 ⇒ 同一个 checksum）。"""
    parts = []
    for model in (Company, Contact, Membership, Interaction, Lead, Opportunity, Contract, Payment):
        if model is Company:
            ids = session.execute(
                select(model.id).where(model.id == COMPANY_ID).order_by(model.id)
            ).scalars().all()
        else:
            ids = session.execute(
                select(model.id).where(model.company_id == COMPANY_ID).order_by(model.id)
            ).scalars().all()
        parts.append(f"{model.__tablename__}:{','.join(ids)}")
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]


def seed_scale(session: Session, count: int, today: date | None = None) -> dict:
    """按规模造额外的虚构企业（每家都带 8 类对象）⇒ 压测用。

    ⚠️ id 是**确定的**（`scale-<序号>`）⇒ ⇒ 重复跑是幂等的（先删后插）。
    """
    if today is None:
        today = business_today()
    if count <= 0:
        return {"extra_companies": 0}

    ids = [f"{90000000 + i:08d}-0000-4000-8000-000000000000" for i in range(count)]
    for model in (Payment, Contract, Opportunity, Lead, Interaction, Membership, Contact):
        session.execute(delete(model).where(model.company_id.in_(ids)))
    session.execute(delete(Company).where(Company.id.in_(ids)))
    session.flush()

    for index, company_id in enumerate(ids):
        session.add(
            Company(
                id=company_id,
                org_id=ORG_ID,
                site_id=SITE_ID,
                name=f"规模样本企业-{index}（虚构）",
                lifecycle_status="active",
                health_score=50 + (index % 40),
                health_score_at=_ts(today - timedelta(days=index % 30), 9, 0),
                created_by="seed",
            )
        )
        for j in range(3):
            session.add(
                Contact(
                    id=f"{90000000 + index:08d}-1{j:03d}-0000-4000-800000000000",
                    org_id=ORG_ID,
                    site_id=SITE_ID,
                    company_id=company_id,
                    name=f"规模联系人-{index}-{j}（虚构）",
                    title="负责人",
                    mobile=f"1380000{index:04d}",
                    is_primary=(j == 0),
                    created_by="seed",
                )
            )
        for j in range(2):
            session.add(
                Membership(
                    id=f"{90000000 + index:08d}-2{j:03d}-0000-4000-800000000000",
                    org_id=ORG_ID,
                    site_id=SITE_ID,
                    company_id=company_id,
                    tier="standard",
                    start_date=today - timedelta(days=200 + j),
                    end_date=today + timedelta(days=30 * (j + 1)),
                    status="active" if j == 0 else "expired",
                    created_by="seed",
                )
            )
        for j in range(8):
            session.add(
                Interaction(
                    id=f"{90000000 + index:08d}-3{j:03d}-0000-4000-800000000000",
                    org_id=ORG_ID,
                    site_id=SITE_ID,
                    company_id=company_id,
                    type="call",
                    occurred_at=_ts(today - timedelta(days=j * 12), 10, 0),
                    summary=f"[规模样本] 第 {j} 次互动记录",
                    created_by="seed",
                )
            )
        for j in range(4):
            session.add(
                Lead(
                    id=f"{90000000 + index:08d}-4{j:03d}-0000-4000-800000000000",
                    org_id=ORG_ID,
                    site_id=SITE_ID,
                    company_id=company_id,
                    title=f"规模线索-{j}",
                    status="open" if j < 2 else "closed",
                    amount_fen=1_000_000 * (j + 1),
                    created_by="seed",
                )
            )
        for j in range(3):
            session.add(
                Opportunity(
                    id=f"{90000000 + index:08d}-5{j:03d}-0000-4000-800000000000",
                    org_id=ORG_ID,
                    site_id=SITE_ID,
                    company_id=company_id,
                    name=f"规模商机-{j}",
                    stage="open" if j < 2 else "won",
                    expected_first_year_amount_fen=2_000_000 * (j + 1),
                    closed_at=None if j < 2 else _ts(today - timedelta(days=j), 17, 0),
                    created_by="seed",
                )
            )
        for j in range(3):
            session.add(
                Contract(
                    id=f"{90000000 + index:08d}-6{j:03d}-0000-4000-800000000000",
                    org_id=ORG_ID,
                    site_id=SITE_ID,
                    company_id=company_id,
                    contract_no=f"HT-SCALE-{index}-{j}",
                    status="active",
                    amount_fen=3_000_000 * (j + 1),
                    start_date=today - timedelta(days=30),
                    end_date=today + timedelta(days=60 + j),
                    created_by="seed",
                )
            )
        for j in range(4):
            session.add(
                Payment(
                    id=f"{90000000 + index:08d}-7{j:03d}-0000-4000-800000000000",
                    org_id=ORG_ID,
                    site_id=SITE_ID,
                    company_id=company_id,
                    period_no=f"2025Q{j + 1}",
                    status="unpaid" if j else "paid",
                    amount_fen=1_500_000 * (j + 1),
                    due_date=today + timedelta(days=15 * j - 20),
                    paid_at=None if j else _ts(today - timedelta(days=25), 9, 0),
                    created_by="seed",
                )
            )
    session.commit()
    return {"extra_companies": count}


def main() -> int:
    parser = argparse.ArgumentParser(description="企业 360 概览的虚构种子数据")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="先删除本单种子再写入（幂等）",
    )
    args = parser.parse_args()

    url = os.getenv("DATABASE_URL") or os.getenv("APP_DATABASE_URL")
    if not url:
        print("必须设置 DATABASE_URL（例如 postgresql+psycopg://app:app@127.0.0.1:55432/member_space_crm）")
        return 2

    engine = build_engine(url)
    factory = build_session_factory(engine)
    with factory() as session:
        result = seed(session)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
