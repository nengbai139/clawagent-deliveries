"""取证脚本：跑一遍会籍留痕 + 时间轴接口，打印每一步的 HTTP 状态码与响应体。

用法（仓库根目录）：

    export DATABASE_URL='postgresql+psycopg://claw:claw@127.0.0.1:55432/claw2889'
    export APP_DATABASE_URL="$DATABASE_URL"
    python3 scripts/show_membership_history.py

⚠️ **默认跑真 PostgreSQL 16**（订单 #2889 评审退回整改）：交付正文里贴的
就是这段输出 ⇒ ⇒ 证据本身不能是 SQLite 冒烟 ⇒ ⇒ 脚本会先跑
`alembic upgrade head`（走真迁移链）⇒ ⇒ 并把**服务端版本行**打在输出开头。

覆盖场景：
  ① 首次开通（create）
  ② 续约并升档（renewed + upgraded 两个事件）
  ③ 同一会籍改档位（upgraded）
  ④ 日终任务跑两次（第二次不产生新历史）
  ⑤ 合并会籍（源会籍历史仍在企业时间轴里）
  ⑥ 历史接口（游标分页 + 非法游标 422 + limit 越界 422）
  ⑦ 权限（403）与数据范围（404）

⚠️ 全部数据都是**虚构**的。
"""

from __future__ import annotations

import json
import os
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402
from app.core.config import Settings  # noqa: E402
from app.core.db import build_engine, create_all  # noqa: E402
from app.crm.change_log import ensure_change_log_table  # noqa: E402
from app.crm.membership_service import (  # noqa: E402
    create_membership,
    merge_membership,
    renew_membership,
    run_daily_status_sync,
    update_membership,
)
from app.crm.models import Company  # noqa: E402
from app.iam.auth.passwords import hash_password  # noqa: E402
from app.iam.models import Employee  # noqa: E402
from app.main import create_app  # noqa: E402


def _alembic_upgrade(url: str) -> None:
    """跑真迁移链（走仓库里的 migrations/versions/*.py）。"""
    from alembic import command
    from alembic.config import Config

    os.environ["APP_DATABASE_URL"] = url
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")


def _server_banner(engine) -> str:
    """取**服务端自己的版本行**（评审要看的就是这个）。"""
    try:
        with engine.begin() as conn:
            row = conn.execute(text("select version()")).scalar()
        return str(row).strip()
    except Exception as exc:  # pragma: no cover - 取不到就说明白
        return f"（取不到服务端版本：{exc}）"


def _truncate_business_tables(engine) -> None:
    """清掉业务表（真 PG 是持久库 ⇒ 脚本要能反复跑）。"""
    tables = [
        "crm_change_log",
        "crm_memberships",
        "crm_companies",
        "audit_logs",
        "user_identities",
        "employees",
    ]
    existing = []
    with engine.begin() as conn:
        for name in tables:
            row = conn.execute(
                text("select 1 from information_schema.tables where table_name=:n"),
                {"n": name},
            ).first()
            if row:
                existing.append(name)
    if not existing:
        return
    names = ", ".join(f'"{t}"' for t in existing)
    with engine.begin() as conn:
        if engine.dialect.name == "postgresql":
            conn.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))
        else:
            for t in existing:
                conn.execute(text(f'DELETE FROM "{t}"'))


TODAY = date(2026, 11, 30)


def show(title: str, status_code: int, payload) -> None:
    print(f"\n### {title}")
    print(f"HTTP {status_code}")
    if isinstance(payload, (dict, list)):
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(payload)


def main() -> None:
    # ⚠️ **默认跑真 PostgreSQL 16**（实测 2026-12-01，订单 #2889 评审退回整改）：
    #
    # 评审退回理由是「验收证据全部来自内存 SQLite」⇒ ⇒ 而这个取证脚本正是
    # 交付正文里贴的那段响应输出 ⇒ ⇒ 它跑在 SQLite 上 ⇒ ⇒ **证据本身就是
    # 退回理由指向的东西** ⇒ ⇒ 所以这里改成：读 `DATABASE_URL`（或
    # `TEST_DATABASE_URL`）⇒ ⇒ **先跑 alembic upgrade head**（走真迁移链）
    # ⇒ ⇒ 再补建桩表 `crm_change_log`（它独立 metadata，不进主迁移链）。
    #
    # ⚠️ **不再有 SQLite 回退**：要 SQLite 冒烟请显式设
    #    `ALLOW_SQLITE_EVIDENCE=1` ⇒ ⇒ 那份输出**必须自己注明**是 SQLite
    #    （脚本会把这件事打在输出开头）⇒ ⇒ 免得又混进交付证据。
    url = (os.getenv("DATABASE_URL") or os.getenv("TEST_DATABASE_URL") or "").strip()
    if not url:
        sys.stderr.write(
            "未设 DATABASE_URL / TEST_DATABASE_URL ⇒ 验收路径是 PostgreSQL 16。\n"
            "例：export DATABASE_URL='postgresql+psycopg://claw:claw@127.0.0.1:55432/claw2889'\n"
            "（要 SQLite 冒烟请显式设 ALLOW_SQLITE_EVIDENCE=1，但那份输出不能当交付证据）\n"
        )
        raise SystemExit(2)
    if url.startswith("sqlite") and os.getenv("ALLOW_SQLITE_EVIDENCE") != "1":
        sys.stderr.write(
            "DATABASE_URL 指向 SQLite ⇒ 需要显式 ALLOW_SQLITE_EVIDENCE=1 才继续，\n"
            "且这份输出**不能当交付证据**（本单验收路径是 PostgreSQL 16）。\n"
        )
        raise SystemExit(2)

    if url.startswith("sqlite"):
        print("### ⚠️ 本次输出跑在 SQLite 上 ⇒ 不是验收证据（验收路径是 PostgreSQL 16）")
        engine = build_engine(url)
        create_all(engine)
    else:
        # 真栈：先走迁移链，再补桩表。
        _alembic_upgrade(url)
        engine = build_engine(url)
        with engine.begin() as conn:
            conn.execute(text("DROP TABLE IF EXISTS crm_change_log CASCADE"))
        print(f"### 数据库：{_server_banner(engine)}")
    ensure_change_log_table(engine)
    # ⚠️ **清表**：内存 SQLite 每次都是全新库 ⇒ ⇒ 脚本重跑不会撞唯一约束；
    #    真 PG 是**持久库** ⇒ ⇒ 不清就会撞 `ix_employees_username` ⇒ ⇒
    #    而「第二次跑挂掉」会被误读成「功能有问题」⇒ ⇒ 每次跑前清业务表。
    _truncate_business_tables(engine)

    settings = Settings(app_env="local", database_url=url)
    app = create_app(settings=settings, engine=engine)
    session_factory = app.state.session_factory

    with session_factory() as session:
        employee = Employee(
            org_id="org-001",
            site_id="site-001",
            username="zhang.san",
            display_name="张三（虚构）",
            password_hash=hash_password("correct-horse-battery", iterations=1000),
            created_by="script",
        )
        session.add(employee)
        session.commit()
        session.refresh(employee)

        company = Company(
            org_id="org-001",
            site_id="site-001",
            name="虚构科技有限公司",
            credit_code="FICTIVE-0001",
            created_by="script",
        )
        session.add(company)
        session.commit()
        session.refresh(company)

        # ① 首次开通
        m1 = create_membership(
            session,
            company=company,
            tier="standard",
            start_date=date(2025, 1, 1),
            end_date=date(2026, 1, 1),
            seat_count=10,
            annual_fee_fen=1200000,
            contract_id="CT-FICT-2025-001",
            actor=employee,
        )
        # ② 续约并升档（standard → premium）
        m2 = renew_membership(
            session,
            previous=m1,
            tier="premium",
            start_date=date(2026, 1, 1),
            end_date=date(2027, 1, 1),
            seat_count=20,
            annual_fee_fen=3000000,
            contract_id="CT-FICT-2026-002",
            actor=employee,
        )
        # ③ 同一会籍改档位（premium → strategic）
        update_membership(session, membership=m2, actor=employee, tier="strategic")
        session.commit()

        # ④ 日终任务：会籍 A 已过期 ⇒ 派生出 expired；再跑一次不应新增历史
        m3 = create_membership(
            session,
            company=company,
            tier="flex",
            start_date=date(2026, 1, 1),
            end_date=date(2026, 6, 1),
            actor=employee,
        )
        first_run = run_daily_status_sync(session, today=TODAY)
        second_run = run_daily_status_sync(session, today=TODAY)
        session.commit()

        # ⑤ 合并：m3 合并到 m2
        merge_membership(session, source=m3, target=m2, actor=employee)
        session.commit()

        company_id = company.id
        m1_id, m2_id = m1.id, m2.id
        session.expunge_all()

    with TestClient(app) as client:
        login = client.post(
            "/api/iam/auth/login",
            json={"username": "zhang.san", "password": "correct-horse-battery"},
        )
        token = login.json()["access_token"]
        auth = {"Authorization": f"Bearer {token}"}

        # ⑥ 历史接口
        resp = client.get(f"/api/crm/memberships/{m2_id}/history?limit=1", headers=auth)
        show("① 历史接口（limit=1，游标分页）", resp.status_code, resp.json())

        cursor = resp.json()["next_cursor"]
        resp2 = client.get(
            f"/api/crm/memberships/{m2_id}/history?limit=1&cursor={cursor}", headers=auth
        )
        show("② 历史接口（第二页，游标排他）", resp2.status_code, resp2.json())

        resp3 = client.get(
            f"/api/crm/memberships/{m2_id}/history?cursor=not-a-cursor", headers=auth
        )
        show("③ 历史接口（非法游标 ⇒ 422）", resp3.status_code, resp3.json())

        resp4 = client.get(
            f"/api/crm/memberships/{m2_id}/history?limit=101", headers=auth
        )
        show(
            "④ 历史接口（limit=101 ⇒ 422）",
            resp4.status_code,
            resp4.json() if resp4.headers.get("content-type", "").startswith("application/json") else resp4.text,
        )

        # ⑦ 时间轴
        resp5 = client.get(
            f"/api/crm/companies/{company_id}/membership-timeline", headers=auth
        )
        show("⑤ 企业时间轴（含已合并会籍）", resp5.status_code, resp5.json())

        # ⑧ 权限与数据范围
        from app.crm.permissions import CrossOrgIamProvider, DenyIamProvider

        app.state.iam_provider = DenyIamProvider()
        resp6 = client.get(f"/api/crm/memberships/{m2_id}/history", headers=auth)
        show("⑥ 无权限 ⇒ 403", resp6.status_code, resp6.json())

        app.state.iam_provider = CrossOrgIamProvider()
        resp7 = client.get(f"/api/crm/memberships/{m2_id}/history", headers=auth)
        show("⑦ 越界（数据范围外）⇒ 404", resp7.status_code, resp7.json())

    print("\n### 日终任务幂等")
    print(f"首轮派生状态变化的会籍：{first_run}")
    print(f"第二轮（状态未变）：{second_run}")
    print(f"日终任务派生 ⇒ actor_type=system；会籍 {m1_id} 的历史见上面 ①。")


if __name__ == "__main__":
    main()
