"""会员等级接口（参考解）。

实现要点：
- GET /level、POST /sync 统一校验 Bearer 令牌；
- GET /level 支持 openid 可选过滤与分页（按 points DESC, id ASC 排序）；
- POST /sync 通过 idempotency_keys 表实现幂等，并在 SQLite 事务内原子完成。
"""

from __future__ import annotations

import hashlib
import json
import sqlite3

from fastapi import APIRouter, HTTPException, Query, Request

import auth
import db

router = APIRouter()


def _bad_request(code: str, message: str) -> HTTPException:
    return HTTPException(status_code=400, detail={"code": code, "message": message})


def _require_auth(request: Request) -> dict:
    header = request.headers.get("authorization")
    scheme, _, token = (header or "").partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(
            status_code=401,
            detail={"code": "unauthenticated", "message": "缺少访问令牌"},
        )
    try:
        payload = auth.verify_authorization(header)
    except auth.TokenError as exc:
        raise HTTPException(
            status_code=401,
            detail={"code": "invalid_token", "message": str(exc)},
        ) from exc
    return payload


def _parse_int(
    raw: str | None,
    name: str,
    default: int,
    minimum: int,
    maximum: int | None = None,
) -> int:
    if raw is None:
        return default
    text = str(raw).strip()
    try:
        value = int(text)
    except (TypeError, ValueError) as exc:
        raise _bad_request("invalid_request", f"{name} 必须是整数") from exc
    if value < minimum or (maximum is not None and value > maximum):
        bound = f"[{minimum}, {maximum}]" if maximum is not None else f">= {minimum}"
        raise _bad_request("invalid_request", f"{name} 超出范围（{bound}）")
    return value


def _query_members(
    conn: sqlite3.Connection,
    openid_filter: str | None,
    page: int,
    size: int,
) -> tuple[list[dict], int]:
    where = ""
    params: list[object] = []
    if openid_filter is not None:
        where = " WHERE openid = ?"
        params.append(openid_filter)
    total = conn.execute(
        f"SELECT COUNT(*) AS c FROM members{where}", params
    ).fetchone()["c"]
    offset = (page - 1) * size
    rows = conn.execute(
        "SELECT id, openid, level, points, updated_at FROM members"
        f"{where} ORDER BY points DESC, id ASC LIMIT ? OFFSET ?",
        [*params, size, offset],
    ).fetchall()
    items = [dict(row) for row in rows]
    return items, int(total)


def _load_replay(
    conn: sqlite3.Connection, idem_key: str, request_hash: str
) -> dict | None:
    row = conn.execute(
        "SELECT request_hash, status_code, response_json FROM idempotency_keys WHERE key = ?",
        (idem_key,),
    ).fetchone()
    if row is None:
        return None
    if row["request_hash"] != request_hash:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "idempotency_key_conflict",
                "message": "幂等键已用于不同的请求内容",
            },
        )
    response = json.loads(row["response_json"])
    response["replayed"] = True
    return response


def _save_idempotency(
    conn: sqlite3.Connection,
    idem_key: str,
    request_hash: str,
    response: dict,
) -> None:
    conn.execute(
        "INSERT INTO idempotency_keys"
        " (key, request_hash, status_code, response_json, created_at)"
        " VALUES (?, ?, ?, ?, ?)",
        (
            idem_key,
            request_hash,
            200,
            json.dumps(response, ensure_ascii=False, sort_keys=True),
            db.utcnow(),
        ),
    )


def _safe_rollback(conn: sqlite3.Connection) -> None:
    try:
        conn.execute("ROLLBACK")
    except sqlite3.Error:
        pass


@router.get("/level")
def get_level(
    request: Request,
    openid: str | None = Query(default=None),
    page: str | None = Query(default=None),
    size: str | None = Query(default=None),
):
    """查询会员等级：openid 可选过滤，分页返回，按 points DESC、id ASC 排序。"""
    _require_auth(request)

    openid_filter = openid.strip() if openid is not None else None
    if openid_filter == "":
        openid_filter = None
    if openid_filter is not None and len(openid_filter) > 64:
        raise _bad_request("invalid_request", "openid 长度不超过 64")

    page_value = _parse_int(page, "page", 1, minimum=1)
    size_value = _parse_int(size, "size", 10, minimum=1, maximum=50)

    conn = db.connect()
    try:
        items, total = _query_members(conn, openid_filter, page_value, size_value)
    finally:
        conn.close()

    total_pages = (total + size_value - 1) // size_value if total else 0
    return {
        "items": items,
        "page": page_value,
        "size": size_value,
        "total": total,
        "total_pages": total_pages,
        "has_next": page_value * size_value < total,
    }


@router.post("/sync")
async def sync_member(request: Request):
    """同步会员等级：按 Idempotency-Key 幂等，同 key 同载荷重放，同 key 异载荷 409。"""
    _require_auth(request)

    idem_key = (request.headers.get("idempotency-key") or "").strip()
    if not idem_key:
        raise _bad_request("idempotency_key_required", "缺少 Idempotency-Key 请求头")
    if len(idem_key) > 128:
        raise _bad_request("idempotency_key_required", "Idempotency-Key 长度不超过 128")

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

    canonical = json.dumps(
        {"openid": openid, "level": level, "points": points},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    request_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    conn = db.connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        replay = _load_replay(conn, idem_key, request_hash)
        if replay is not None:
            conn.execute("COMMIT")
            return replay

        now = db.utcnow()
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

        member = {
            "id": member_id,
            "openid": openid,
            "level": level,
            "points": points,
            "updated_at": now,
        }
        response = {
            "status": "synced",
            "member": member,
            "replayed": False,
            "created": created,
        }
        _save_idempotency(conn, idem_key, request_hash, response)
        conn.execute("COMMIT")
        return response
    except HTTPException:
        _safe_rollback(conn)
        raise
    except sqlite3.IntegrityError:
        # 并发同 key 竞争：回读先落库的那一次响应
        _safe_rollback(conn)
        try:
            conn.execute("BEGIN IMMEDIATE")
            replay = _load_replay(conn, idem_key, request_hash)
            conn.execute("COMMIT")
        except HTTPException:
            _safe_rollback(conn)
            raise
        except sqlite3.Error:
            _safe_rollback(conn)
            raise
        if replay is not None:
            return replay
        raise HTTPException(
            status_code=500,
            detail={"code": "internal_error", "message": "幂等键写入冲突"},
        )
    except sqlite3.Error:
        _safe_rollback(conn)
        raise
    finally:
        conn.close()
