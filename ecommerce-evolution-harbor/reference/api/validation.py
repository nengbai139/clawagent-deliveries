"""入参校验与时间戳规范化。"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .errors import ValidationError


def require_non_empty_str(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field} must be a non-empty string")
    return value


def require_int(value: Any, field: str, *, min_value: int | None = None) -> int:
    # bool 是 int 的子类，必须显式拒绝 True/False
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(f"{field} must be an integer")
    if min_value is not None and value < min_value:
        raise ValidationError(f"{field} must be >= {min_value}")
    return value


def normalize_timestamp(value: Any, field: str) -> str:
    """把入参规范为 UTC ISO-8601（`YYYY-MM-DDTHH:MM:SSZ`）；None 取当前 UTC 时间。"""
    if value is None:
        dt = datetime.now(timezone.utc)
    else:
        if not isinstance(value, str) or not value.strip():
            raise ValidationError(f"{field} must be an ISO-8601 timestamp string")
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValidationError(f"{field} is not a valid ISO-8601 timestamp: {value!r}") from exc
        if dt.tzinfo is None:
            raise ValidationError(f"{field} must include a timezone offset")
    dt = dt.astimezone(timezone.utc).replace(microsecond=0)
    return dt.isoformat().replace("+00:00", "Z")
