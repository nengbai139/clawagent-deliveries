"""取证脚本：把报备接口的关键流程跑一遍，打印每一步的 HTTP 状态码与响应体。

用法（**必须连真 PostgreSQL 16**，SQLite 冒烟不算交付证据）：

    export DATABASE_URL='postgresql+psycopg://claw:claw@127.0.0.1:55432/claw2913'
    python3 scripts/show_ref_flow.py

覆盖：提交（归属判定通过 / 被占客户拒绝）、撤回、撤回后别的报备方可被受理、
列表脱敏、详情时间线、限流 429、访问他人报备 404。

⚠️ 脚本会先跑 `alembic upgrade head`（表由**迁移链**建出来），
   并清掉演示用报备方（chan-001 / intro-001）的历史数据 ⇒ 可重复执行。
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.core.db import build_engine  # noqa: E402
from app.iam.auth.tokens import issue_access_token  # noqa: E402
from app.main import create_app  # noqa: E402

SECRET = "demo-only-secret"
DEMO_SUBJECTS = ("chan-001", "intro-001")


def _auth(subject: str, reporter_type: str = "channel") -> dict:
    token = issue_access_token(
        employee_id=subject,
        org_id="org-001",
        amr="pwd",
        secret=SECRET,
        ttl_seconds=3600,
        extra_claims={"reporter_type": reporter_type},
    )
    return {"Authorization": f"Bearer {token}"}


def _payload(customer: str, mobile: str = "13812345678") -> dict:
    return {
        "customer_name": customer,
        "customer_uscc": None,
        "contact_name": "联系人（虚构）",
        "contact_mobile": mobile,
        "intended_product": "会员年卡",
        "remark": "备注（虚构）",
    }


# 摘要里要留的字段（完整响应体见对应测试）
SUMMARY_KEYS = (
    "id",
    "status",
    "reason_code",
    "customer",
    "contact",
    "intended_product",
    "submitted_at",
    "protection_period_end_at",
    "withdrawn_at",
    "reward_status",
    "code",
    "message",
    "total",
)


def show(title: str, response, *, full: bool = False) -> dict:
    """打印一步的 HTTP 状态码与响应体。

    `full=True` ⇒ 打印完整响应体（用于留证）；否则只打印摘要字段（正文太长）。
    """
    print(f"\n### {title}")
    print(f"HTTP {response.status_code}")
    try:
        body = response.json()
    except ValueError:
        body = response.text
    if full or not isinstance(body, dict):
        print(json.dumps(body, ensure_ascii=False, indent=2))
    else:
        summary = {k: body[k] for k in SUMMARY_KEYS if k in body}
        if "items" in body:
            summary["items"] = [
                {
                    "id": item.get("id"),
                    "status": item.get("status"),
                    "contact": item.get("contact"),
                }
                for item in body["items"]
            ]
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    return body


def _database_url() -> str:
    """连接串只从环境变量读；验收路径只认真 PostgreSQL 16。"""
    for key in ("DATABASE_URL", "TEST_DATABASE_URL", "APP_DATABASE_URL"):
        raw = (os.getenv(key) or "").strip()
        if not raw:
            continue
        if raw.startswith("sqlite"):
            raise SystemExit(
                f"{key} 指向 SQLite ⇒ 验收请用 PostgreSQL 16"
                "（形如 postgresql+psycopg://user:pass@127.0.0.1:5432/db）"
            )
        return raw
    raise SystemExit(
        "未设置 DATABASE_URL ⇒ 先 export DATABASE_URL="
        "'postgresql+psycopg://user:pass@127.0.0.1:5432/db'"
    )


def _migrate(url: str) -> None:
    """表由**迁移链**建出来（不是 create_all）。"""
    from alembic import command
    from alembic.config import Config

    os.environ["APP_DATABASE_URL"] = url
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")


def _clean_demo_data(engine) -> None:
    """清掉演示用报备方的历史数据 ⇒ 脚本可重复执行。"""
    from sqlalchemy import delete

    with engine.begin() as conn:
        reporter_ids = [
            row[0]
            for row in conn.exec_driver_sql(
                "select id from ref_reporters where iam_subject in ('chan-001','intro-001')"
            )
        ]
        if not reporter_ids:
            return
        ids = ", ".join(f"'{rid}'" for rid in reporter_ids)
        conn.exec_driver_sql(
            f"delete from ref_report_events where report_id in "
            f"(select id from ref_reports where reporter_id in ({ids}))"
        )
        conn.exec_driver_sql(f"delete from ref_reports where reporter_id in ({ids})")
        conn.exec_driver_sql(f"delete from ref_reporters where id in ({ids})")


def main() -> int:
    url = _database_url()
    _migrate(url)
    engine = build_engine(url)
    _clean_demo_data(engine)

    settings = Settings(
        app_env="local",
        database_url=url,
        token_secret=SECRET,
        ref_daily_report_limit=4,  # 演示用：小额度，方便看到 429
    )
    app = create_app(settings=settings, engine=engine)
    client = TestClient(app)

    a = _auth("chan-001", "channel")
    b = _auth("intro-001", "introducer")
    customer = "杭州虚构科技有限公司"

    r1 = client.post("/api/ref/reports", json=_payload(customer), headers=a)
    body1 = show("① 渠道方 A 提交报备（归属判定通过）", r1)
    report_id = body1["id"]

    show(
        "② 转介绍人 B 报同一企业（客户已被占用 ⇒ 归属判定不通过）",
        client.post("/api/ref/reports", json=_payload(customer), headers=b),
    )

    show(
        "③ A 撤回报备（⇒ 释放客户标识）",
        client.post(f"/api/ref/reports/{report_id}/withdraw", headers=a),
    )

    body4 = show(
        "④ B 再报同一企业（⇒ 可以被 accepted）",
        client.post("/api/ref/reports", json=_payload(customer), headers=b),
    )

    show(
        "⑤ A 的报备列表（联系人手机号脱敏）",
        client.get("/api/ref/reports", headers=a),
        full=True,
    )

    show(
        "⑥ B 看自己那条报备的详情（状态时间线）",
        client.get(f"/api/ref/reports/{body4['id']}", headers=b),
        full=True,
    )

    show(
        "⑦ B 访问 A 的报备详情（⇒ 404）",
        client.get(f"/api/ref/reports/{report_id}", headers=b),
        full=True,
    )

    # 限流：额度 4 单 ⇒ 第 5 单 429（① 已用 1 单，这里再补 3 单 ⇒ 共 4 单）
    for i in range(3):
        client.post("/api/ref/reports", json=_payload(f"虚构企业{i}（杭州）"), headers=a)
    show(
        "⑧ 超出当日额度（⇒ 429）",
        client.post("/api/ref/reports", json=_payload("虚构企业X（杭州）"), headers=a),
        full=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
