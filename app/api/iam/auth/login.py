"""账号密码登录接口（订单 #2949）。

POST /api/iam/auth/login
    请求 {org_code, login_name, password}；成功三选一：
      ① 已开启 TOTP ⇒ {step: 'totp_required', challenge_id, expires_in: 300}
      ② must_change_password ⇒ {step: 'password_change_required', challenge_id}
      ③ 未开启 TOTP 且当前环境允许免二次验证（仅 dev）⇒ 直接返回令牌
    失败统一 401「账号或密码错误」；locked/disabled 账号 403；临时锁/限流 423+剩余秒数。

POST /api/iam/auth/challenge/consume
    一次性消费登录 challenge（供后续 TOTP 验码 / 改密接口复用）。
"""

from __future__ import annotations

import logging
from typing import Literal, Union

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_redis, get_session, get_settings
from app.core.config import Settings
from app.core.errors import error_body
from app.iam.auth.auth_state import (
    LoginChallengeStore,
    build_account_lock,
    build_ip_lock,
)
from app.iam.auth.events import (
    EVENT_LOGIN,
    REASON_ACCOUNT_DISABLED,
    REASON_ACCOUNT_LOCKED,
    REASON_ACCOUNT_TEMPORARILY_LOCKED,
    REASON_INVALID_PASSWORD,
    REASON_IP_RATE_LIMITED,
    REASON_LOGIN_COMPLETE,
    REASON_MFA_REQUIRED,
    REASON_PASSWORD_CHANGE_REQUIRED,
    REASON_TOTP_REQUIRED,
    REASON_UNKNOWN_ACCOUNT,
    RESULT_FAILURE,
    RESULT_SUCCESS,
    record_auth_event,
)
from app.iam.auth.passwords import verify_dummy_password, verify_password
from app.iam.auth.service import AMR_PASSWORD, issue_login_tokens
from app.iam.models import Employee, STATUS_DISABLED, STATUS_LOCKED

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/iam/auth", tags=["iam-auth"])

_INVALID_CREDENTIALS_BODY = error_body("invalid_credentials", "账号或密码错误")


class LoginRequest(BaseModel):
    org_code: str
    login_name: str
    password: str


class ChallengeConsumeRequest(BaseModel):
    challenge_id: str


# ---- 三类成功体 / 错误体（同时用于 OpenAPI 文档）----
class EmployeeBrief(BaseModel):
    id: str
    org_id: str
    username: str
    display_name: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str
    expires_in: int
    amr: str
    employee: EmployeeBrief


class TotpRequiredResponse(BaseModel):
    step: Literal["totp_required"]
    challenge_id: str
    expires_in: int


class PasswordChangeRequiredResponse(BaseModel):
    step: Literal["password_change_required"]
    challenge_id: str


class ChallengeConsumeResponse(BaseModel):
    step: str


class ErrorBody(BaseModel):
    code: str
    message: str


class LockedResponse(ErrorBody):
    remaining_seconds: int


LoginSuccess = Union[
    TotpRequiredResponse, PasswordChangeRequiredResponse, TokenResponse
]


def client_ip(request: Request, settings: Settings) -> str:
    """取客户端 IP：默认用直连地址；仅在显式声明可信代理时信任 X-Forwarded-For。"""
    if settings.login_trust_x_forwarded_for:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[0].strip()[:64]
    if request.client and request.client.host:
        return request.client.host[:64]
    return "unknown"


def _user_agent(request: Request) -> str:
    return (request.headers.get("user-agent", "") or "")[:255]


def _write_event(
    session: Session,
    *,
    org_id: str,
    user_id: str | None,
    result: str,
    reason_code: str,
    ip: str,
    user_agent: str,
) -> JSONResponse | None:
    """写一条认证事件；落库失败按 503 处理且不签发后续材料。"""
    try:
        record_auth_event(
            session,
            org_id=org_id,
            user_id=user_id,
            event_type=EVENT_LOGIN,
            result=result,
            reason_code=reason_code,
            ip=ip,
            user_agent=user_agent,
        )
        session.commit()
        return None
    except Exception:  # noqa: BLE001 —— 事件落库失败要 fail-closed
        logger.exception("auth_event 写入失败 org_id=%s", org_id)
        session.rollback()
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=error_body("event_write_failed", "认证事件写入失败，请稍后重试"),
        )


def _find_employee(session: Session, org_code: str, login_name: str) -> Employee | None:
    stmt = select(Employee).where(
        Employee.org_id == org_code,
        Employee.username == login_name,
        Employee.deleted_at.is_(None),
    )
    return session.execute(stmt).scalar_one_or_none()


@router.post(
    "/login",
    response_model=LoginSuccess,
    responses={
        401: {"model": ErrorBody, "description": "账号或密码错误"},
        403: {"model": ErrorBody, "description": "账号锁定/停用，或当前环境不允许免二次验证"},
        423: {"model": LockedResponse, "description": "账号临时锁定或来源 IP 限流"},
        503: {"model": ErrorBody, "description": "认证事件写入失败"},
    },
)
def login(
    payload: LoginRequest,
    request: Request,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
    redis_client=Depends(get_redis),
):
    ip = client_ip(request, settings)
    ua = _user_agent(request)

    # ① 来源 IP 限流（先于账号解析：这是按 IP 的全局门槛）
    ip_lock = build_ip_lock(redis_client, settings)
    ip_remaining = ip_lock.check_locked(ip)
    if ip_remaining is not None:
        resp = _write_event(
            session,
            org_id=payload.org_code,
            user_id=None,
            result=RESULT_FAILURE,
            reason_code=REASON_IP_RATE_LIMITED,
            ip=ip,
            user_agent=ua,
        )
        if resp:
            return resp
        return JSONResponse(
            status_code=status.HTTP_423_LOCKED,
            content={
                "code": "ip_rate_limited",
                "message": "尝试过于频繁，请稍后再试",
                "remaining_seconds": ip_remaining,
            },
        )

    # ② 账号解析
    employee = _find_employee(session, payload.org_code, payload.login_name)

    # ③ 账号临时锁（密码正确与否都先按锁拒绝，锁内一律 423）
    if employee is not None:
        account_lock = build_account_lock(redis_client, settings)
        account_remaining = account_lock.check_locked(employee.id)
        if account_remaining is not None:
            resp = _write_event(
                session,
                org_id=employee.org_id,
                user_id=employee.id,
                result=RESULT_FAILURE,
                reason_code=REASON_ACCOUNT_TEMPORARILY_LOCKED,
                ip=ip,
                user_agent=ua,
            )
            if resp:
                return resp
            return JSONResponse(
                status_code=status.HTTP_423_LOCKED,
                content={
                    "code": "account_temporarily_locked",
                    "message": "失败次数过多，账号已临时锁定",
                    "remaining_seconds": account_remaining,
                },
            )

    # ④ 同算法验密（账号不存在也跑一次假哈希，耗时接近 ⇒ 抗账号枚举）
    if employee is None:
        verify_dummy_password(payload.password)
        ip_lock.record_failure(ip)
        resp = _write_event(
            session,
            org_id=payload.org_code,
            user_id=None,
            result=RESULT_FAILURE,
            reason_code=REASON_UNKNOWN_ACCOUNT,
            ip=ip,
            user_agent=ua,
        )
        if resp:
            return resp
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content=_INVALID_CREDENTIALS_BODY,
        )

    if not verify_password(payload.password, employee.password_hash):
        build_account_lock(redis_client, settings).record_failure(employee.id)
        ip_lock.record_failure(ip)
        resp = _write_event(
            session,
            org_id=employee.org_id,
            user_id=employee.id,
            result=RESULT_FAILURE,
            reason_code=REASON_INVALID_PASSWORD,
            ip=ip,
            user_agent=ua,
        )
        if resp:
            return resp
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content=_INVALID_CREDENTIALS_BODY,
        )

    # ⑤ 状态判断（密码正确才走到这）：locked / disabled ⇒ 403（软删除已在查询里过滤 ⇒ 走 401）
    if employee.status == STATUS_LOCKED or employee.status == STATUS_DISABLED:
        reason = (
            REASON_ACCOUNT_LOCKED
            if employee.status == STATUS_LOCKED
            else REASON_ACCOUNT_DISABLED
        )
        resp = _write_event(
            session,
            org_id=employee.org_id,
            user_id=employee.id,
            result=RESULT_FAILURE,
            reason_code=reason,
            ip=ip,
            user_agent=ua,
        )
        if resp:
            return resp
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content=error_body("employee_not_active", "员工账号不可用，无法登录"),
        )

    # ⑥ 凭据正确 ⇒ 清零账号与来源 IP 的失败计数
    build_account_lock(redis_client, settings).clear(employee.id)
    ip_lock.clear(ip)

    challenge_store = LoginChallengeStore(
        redis_client, ttl_seconds=settings.login_challenge_ttl_seconds
    )

    # ⑦ 三选一分支
    if employee.totp_enabled:
        challenge_id = challenge_store.issue(
            employee_id=employee.id, org_id=employee.org_id, step=REASON_TOTP_REQUIRED
        )
        resp = _write_event(
            session,
            org_id=employee.org_id,
            user_id=employee.id,
            result=RESULT_SUCCESS,
            reason_code=REASON_TOTP_REQUIRED,
            ip=ip,
            user_agent=ua,
        )
        if resp:
            return resp
        return {
            "step": "totp_required",
            "challenge_id": challenge_id,
            "expires_in": settings.login_challenge_ttl_seconds,
        }

    if employee.must_change_password:
        challenge_id = challenge_store.issue(
            employee_id=employee.id,
            org_id=employee.org_id,
            step=REASON_PASSWORD_CHANGE_REQUIRED,
        )
        resp = _write_event(
            session,
            org_id=employee.org_id,
            user_id=employee.id,
            result=RESULT_SUCCESS,
            reason_code=REASON_PASSWORD_CHANGE_REQUIRED,
            ip=ip,
            user_agent=ua,
        )
        if resp:
            return resp
        return {
            "step": "password_change_required",
            "challenge_id": challenge_id,
        }

    if not settings.direct_token_allowed:
        # 生产环境不允许免二次验证：账号既未启用 TOTP 又无改密要求 ⇒ fail-closed
        resp = _write_event(
            session,
            org_id=employee.org_id,
            user_id=employee.id,
            result=RESULT_FAILURE,
            reason_code=REASON_MFA_REQUIRED,
            ip=ip,
            user_agent=ua,
        )
        if resp:
            return resp
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content=error_body("mfa_required", "当前环境不允许免二次验证登录，请先启用 TOTP"),
        )

    tokens = issue_login_tokens(employee=employee, amr=AMR_PASSWORD, settings=settings)
    resp = _write_event(
        session,
        org_id=employee.org_id,
        user_id=employee.id,
        result=RESULT_SUCCESS,
        reason_code=REASON_LOGIN_COMPLETE,
        ip=ip,
        user_agent=ua,
    )
    if resp:
        return resp
    return tokens


@router.post(
    "/challenge/consume",
    response_model=ChallengeConsumeResponse,
    responses={
        401: {"model": ErrorBody, "description": "登录挑战无效、已使用或已过期"},
    },
)
def consume_challenge(
    payload: ChallengeConsumeRequest,
    settings: Settings = Depends(get_settings),
    redis_client=Depends(get_redis),
):
    """一次性消费登录 challenge：第一次 200，第二次/过期/不存在一律 401。"""
    store = LoginChallengeStore(
        redis_client, ttl_seconds=settings.login_challenge_ttl_seconds
    )
    data = store.consume(payload.challenge_id)
    if data is None:
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content=error_body("challenge_invalid", "登录挑战无效、已使用或已过期"),
        )
    return {"step": data.get("step")}
