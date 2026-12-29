"""会员等级接口（初始 workspace，含待修复缺陷）。

缺陷提示（详见 TASK.md）：
1. GET /level 与 POST /sync 均未校验 Bearer 令牌；
2. GET /level 分页恒为空（items 永远返回 []）；
3. POST /sync 未按 Idempotency-Key 做幂等去重。
"""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, HTTPException, Query, Request

import db

router = APIRouter()


def _bad_request(code: str, message: str) -> HTTPException:
    return HTTPException(status_code=400, detail={"code": code, "message": message})


@router.get("/level")
def get_level(
    openid: str | None = Query(default=None),
    page: int = Query(default=1),
    size: int = Query(default=10),
):
    """查询会员等级。

    TODO（待修复）：
    - 缺少 Bearer 令牌校验；
    - 缺少分页/排序/参数校验，当前 items 恒为空。
    """
    _ = openid
    return {
        "items": [],
        "page": page,
        "size": size,
        "total": 0,
        "total_pages": 0,
        "has_next": False,
    }


@router.post("/sync")
async def sync_member(request: Request):
    """同步会员等级（新增或更新）。

    TODO（待修复）：
    - 缺少 Bearer 令牌校验；
    - 未读取并落库 Idempotency-Key，重复提交会二次写入。
    """
    try:
        payload = await request.json()
    except Exception as exc:  # noqa: BLE001
        raise _bad_request("invalid_request", "请求体必须是 JSON 对象") from exc
    if not isinstance(payload, dict):
        raise _bad_request("invalid_request", "请求体必须是 JSON 对象")

    openid = str(payload.get("openid") or "").strip()
    level = str(payload.get("level") or "").strip()
    points = payload.get("points")
    if not openid or len(openid) > 64:
        raise _bad_request("invalid_request", "openid 必填且长度不超过 64")
    if not level or len(level) > 32:
        raise _bad_request("invalid_request", "level 必填且长度不超过 32")
    if isinstance(points, bool) or not isinstance(points, int) or points < 0:
        raise _bad_request("invalid_request", "points 必须是非负整数")

    now = db.utcnow()
    conn = db.connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT id FROM members WHERE openid = ?", (openid,)
        ).fetchone()
        if row is None:
            cursor = conn.execute(
                "INSERT INTO members (openid, level, points, updated_at) VALUES (?, ?, ?, ?)",
                (openid, level, points, now),
            )
            member_id = cursor.lastrowid
            created = True
        else:
            member_id = row["id"]
            conn.execute(
                "UPDATE members SET level = ?, points = ?, updated_at = ? WHERE id = ?",
                (level, points, now, member_id),
            )
            created = False
        conn.execute("COMMIT")
    except sqlite3.Error:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()

    member = {
        "id": member_id,
        "openid": openid,
        "level": level,
        "points": points,
        "updated_at": now,
    }
    return {"status": "synced", "member": member, "replayed": False, "created": created}
