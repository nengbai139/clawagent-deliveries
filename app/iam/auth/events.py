"""认证事件写入（订单 #2949）。

每次登录尝试都写一条 auth_events，只存九个白名单字段，不存密码、请求体或
challenge 值。成功 / 失败由 result 区分，具体原因由 reason_code 记录。
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.iam.models import AuthEvent

# event_type 目前只有登录一种；将来可扩展 totp_verify / logout 等
EVENT_LOGIN = "login"

RESULT_SUCCESS = "success"
RESULT_FAILURE = "failure"

# reason_code 白名单（机器可读）
REASON_LOGIN_COMPLETE = "login_complete"
REASON_TOTP_REQUIRED = "totp_required"
REASON_PASSWORD_CHANGE_REQUIRED = "password_change_required"
REASON_INVALID_PASSWORD = "invalid_password"
REASON_UNKNOWN_ACCOUNT = "unknown_account"
REASON_ACCOUNT_DISABLED = "account_disabled"
REASON_ACCOUNT_LOCKED = "account_locked"
REASON_ACCOUNT_TEMPORARILY_LOCKED = "account_temporarily_locked"
REASON_IP_RATE_LIMITED = "ip_rate_limited"
REASON_MFA_REQUIRED = "mfa_required"


def record_auth_event(
    session: Session,
    *,
    org_id: str,
    user_id: str | None,
    event_type: str,
    result: str,
    reason_code: str | None,
    ip: str | None,
    user_agent: str | None,
) -> AuthEvent:
    """构造一条认证事件（不 commit，由调用方决定提交时机）。"""
    entry = AuthEvent(
        org_id=org_id,
        user_id=user_id,
        event_type=event_type,
        result=result,
        reason_code=reason_code,
        ip=ip,
        user_agent=user_agent,
    )
    session.add(entry)
    return entry
