"""取证脚本：把报备接口的关键流程跑一遍，打印每一步的 HTTP 状态码与响应体。

用法：
    python3 scripts/show_ref_flow.py

覆盖：提交（归属判定通过 / 被占客户拒绝）、撤回、撤回后别的报备方可被受理、
列表脱敏、详情时间线、限流 429、访问他人报备 404。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.core.db import build_engine, create_all  # noqa: E402
from app.iam.auth.tokens import issue_access_token  # noqa: E402
from app.main import create_app  # noqa: E402

SECRET = "demo-only-secret"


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


def main() -> int:
    settings = Settings(
        app_env="local",
        database_url="sqlite+pysqlite:///:memory:",
        token_secret=SECRET,
        ref_daily_report_limit=3,  # 演示用：小额度，方便看到 429
    )
    engine = build_engine(settings.database_url)
    create_all(engine)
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

    show(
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
        client.get("/api/ref/reports", headers=b),
    )

    show(
        "⑦ B 访问 A 的报备详情（⇒ 404）",
        client.get(f"/api/ref/reports/{report_id}", headers=b),
        full=True,
    )

    # 限流：额度 3 单 ⇒ 第 4 单 429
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
