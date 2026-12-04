"""订单 2963 · 会员列表**测试环境服务**（本地部署的同契约实现）。

用途
----
S2-CRM（CRM 核心对象）的会员列表接口在本单交付环境里尚未提供可访问的测试环境，
因此本文件用 FastAPI 实现**同契约**的会员列表服务，读取 `members.seed.json`
里的**虚构**种子数据，作为压测的目标环境：

* 鉴权：``POST /api/iam/auth/login``（账号口令 → access_token）
  与 ``Authorization: Bearer <token>``；
* 列表：``GET /api/crm/members``
  ``page``（1 起）、``page_size``、``industry``、``lifecycle_status``、
  ``keyword`` + ``search_field``（``enterprise_name`` / ``contact_name``）；
* 组合筛选按 **AND** 生效，关键词为子串匹配。

跑法::

    python3 -m uvicorn member_list_server:app --host 127.0.0.1 --port 18080 --workers 2
    # 或
    python3 member_list_server.py --port 18080

本服务只承载**虚构测试数据**，不含任何真实企业或联系人信息。
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import Response

SEED_PATH = Path(__file__).with_name("members.seed.json")
SEED_VERSION = "members.seed.v1"

# 本地测试环境服务的令牌签名密钥（仅用于本地压测环境；生产由 IAM 统一签发）
TOKEN_SECRET = os.environ.get("TEST_TOKEN_SECRET", "local-perf-secret")

INDUSTRIES = [
    "智能制造",
    "新能源",
    "数字服务",
    "生物医药",
    "现代农业",
    "文化创意",
    "供应链物流",
    "新材料",
]

LIFECYCLE_STATUSES = ["prospect", "active", "dormant", "churned"]

# 登录账号（本地测试环境）：可用环境变量覆盖，未配置时用固定测试账号
DEFAULT_ACCOUNT = os.environ.get("TEST_ACCOUNT", "perf-bot")
DEFAULT_PASSWORD = os.environ.get("TEST_PASSWORD", "perf-bot-local")

app = FastAPI(title="会员空间平台 · 会员列表测试环境服务", version="1.0.0")

_MEMBERS: List[Dict[str, Any]] = []


def issue_token(username: str) -> str:
    """无状态令牌：本地测试环境多进程部署时，各 worker 都能独立校验。"""
    digest = hmac.new(TOKEN_SECRET.encode("utf-8"), username.encode("utf-8"), hashlib.sha256).hexdigest()
    return "local.%s.%s" % (username, digest)


def verify_token(token: str) -> bool:
    static = os.environ.get("TEST_TOKEN")
    if static and hmac.compare_digest(token, static):
        return True
    parts = token.split(".")
    if len(parts) != 3 or parts[0] != "local":
        return False
    return hmac.compare_digest(token, issue_token(parts[1]))


def load_seed(path: Path = SEED_PATH) -> List[Dict[str, Any]]:
    """加载虚构种子数据，并把联系人姓名摊平成搜索用的字符串。"""
    raw = json.loads(path.read_text(encoding="utf-8"))
    members: List[Dict[str, Any]] = []
    for item in raw["members"]:
        contacts = item.get("contacts") or []
        members.append(
            {
                "id": item["id"],
                "org_id": item["org_id"],
                "site_id": item["site_id"],
                "enterprise_name": item["enterprise_name"],
                "industry": item["industry"],
                "lifecycle_status": item["lifecycle_status"],
                "contacts": contacts,
                "contact_names": " ".join(c["name"] for c in contacts),
                "created_at": item["created_at"],
                "updated_at": item["updated_at"],
                "deleted_at": item.get("deleted_at"),
            }
        )
    return members


@app.on_event("startup")
def _startup() -> None:
    global _MEMBERS
    _MEMBERS = load_seed()


def _require_token(authorization: Optional[str]) -> None:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail={"code": "unauthorized"})
    token = authorization.split(" ", 1)[1].strip()
    if not verify_token(token):
        raise HTTPException(status_code=401, detail={"code": "invalid_token"})


@app.get("/healthz")
def healthz() -> Dict[str, Any]:
    return {"status": "ok", "members": len(_MEMBERS), "seed_version": SEED_VERSION}


@app.post("/api/iam/auth/login")
def login(payload: Dict[str, Any]) -> Dict[str, Any]:
    """鉴权替身：只校验本地测试账号，签发内存态访问令牌。"""
    username = payload.get("username")
    password = payload.get("password")
    if not username or not password:
        raise HTTPException(status_code=400, detail={"code": "missing_credentials"})
    if username != DEFAULT_ACCOUNT or password != DEFAULT_PASSWORD:
        raise HTTPException(status_code=401, detail={"code": "bad_credentials"})
    token = issue_token(username)
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": 3600,
        "amr": "pwd",
        "employee": {
            "id": "00000000-0000-4000-8000-000000000001",
            "org_id": "org-perf-001",
            "username": username,
            "display_name": "压测账号（虚构）",
        },
    }


@app.get("/api/crm/members")
def list_members(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    industry: Optional[str] = None,
    lifecycle_status: Optional[str] = None,
    keyword: Optional[str] = None,
    search_field: Optional[str] = None,
    authorization: Optional[str] = Header(default=None),
) -> Response:
    """会员列表：默认列表 / 组合筛选（AND）/ 关键词搜索 / 翻页。"""
    _require_token(authorization)

    rows = _MEMBERS
    if industry:
        rows = [m for m in rows if m["industry"] == industry]
    if lifecycle_status:
        rows = [m for m in rows if m["lifecycle_status"] == lifecycle_status]
    if keyword:
        kw = keyword.strip()
        if search_field == "contact_name":
            rows = [m for m in rows if kw in m["contact_names"]]
        else:  # 默认按企业名搜索
            rows = [m for m in rows if kw in m["enterprise_name"]]

    total = len(rows)
    pages = (total + page_size - 1) // page_size if page_size else 0
    start = (page - 1) * page_size
    window = rows[start : start + page_size]
    items = [
        {
            "id": m["id"],
            "org_id": m["org_id"],
            "site_id": m["site_id"],
            "enterprise_name": m["enterprise_name"],
            "industry": m["industry"],
            "lifecycle_status": m["lifecycle_status"],
            "contacts": m["contacts"],
            "created_at": m["created_at"],
            "updated_at": m["updated_at"],
            "deleted_at": m["deleted_at"],
        }
        for m in window
    ]
    body = {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages,
    }
    # 直接序列化，减少压测时框架层的额外开销
    return Response(content=json.dumps(body, ensure_ascii=False), media_type="application/json")


def main() -> None:
    parser = argparse.ArgumentParser(description="会员列表测试环境服务（本地部署）")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=18080)
    parser.add_argument("--seed", default=str(SEED_PATH))
    args = parser.parse_args()

    import uvicorn

    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
