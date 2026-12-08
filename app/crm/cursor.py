"""游标编解码与键集分页谓词。

游标 = base64url(无填充) 编码的 `{"t": <occurred_at ISO8601>, "id": <uuid>}`。
下一页谓词严格小于末项：`(occurred_at, id) < (cursor.t, cursor.id)`。
坏游标 → `CursorError`（接口层转成 422 `CRM_CURSOR_INVALID`）。
"""

from __future__ import annotations

import base64
import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(frozen=True)
class Cursor:
    occurred_at: datetime
    id: str


class CursorError(ValueError):
    """坏游标（非 base64url / JSON 缺失 / 时间或 UUID 不合法）。"""


def encode_cursor(occurred_at: datetime, id: str) -> str:
    """把一页末项的 (occurred_at, id) 编码成无填充 base64url 字符串。"""
    raw = json.dumps(
        {"t": occurred_at.isoformat(), "id": id},
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def decode_cursor(token: str) -> Cursor:
    """严格解析并校验游标。任何异常都抛 CursorError。"""
    if not token:
        raise CursorError("游标为空")

    try:
        # 容忍缺填充（自己编码的是无填充的，这里补回来再解）。
        padded = token + "=" * (-len(token) % 4)
        raw = base64.urlsafe_b64decode(padded.encode("ascii"))
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise CursorError("游标不是合法的 base64url/JSON") from exc

    if not isinstance(data, dict):
        raise CursorError("游标 JSON 结构不对")

    t = data.get("t")
    rid = data.get("id")
    if not isinstance(t, str) or not isinstance(rid, str):
        raise CursorError("游标缺少 t 或 id 字段")

    try:
        occurred_at = datetime.fromisoformat(t)
    except ValueError as exc:
        raise CursorError("游标里的时间不合法") from exc

    # encode 永远带时区（UTC）；对无时区输入统一按 UTC 解释，避免比较时抛错。
    if occurred_at.tzinfo is None:
        occurred_at = occurred_at.replace(tzinfo=timezone.utc)

    try:
        uuid.UUID(rid)
    except ValueError as exc:
        raise CursorError("游标里的 id 不是 UUID") from exc

    return Cursor(occurred_at=occurred_at, id=rid)


def keyset_predicate(occurred_col, id_col, cursor: Cursor):
    """生成 `(occurred_at, id) < (cursor.t, cursor.id)` 的 SQL 表达式。

    occurred_col / id_col 传 SQLAlchemy 列对象（如 `Interaction.occurred_at`）。
    """
    from sqlalchemy import and_, or_

    return or_(
        occurred_col < cursor.occurred_at,
        and_(occurred_col == cursor.occurred_at, id_col < cursor.id),
    )
