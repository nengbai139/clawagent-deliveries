"""个人信息保险箱接口（契约 v1）。

- POST /api/v1/vault/tokenize   {type, value}          → {token, type, masked}
- POST /api/v1/vault/detokenize {token, reason}        → {value, masked}（需权限 + 理由，写审计）
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.security.audit import (
    ACTION_VAULT_DETOKENIZE,
    ACTION_VAULT_DETOKENIZE_DENIED,
    ACTION_VAULT_TOKENIZE,
    record_audit,
)
from app.security.rbac import (
    ROLE_ADMIN,
    ROLE_OPERATIONS,
    ROLE_RECRUITER,
    ROLE_STATION_MANAGER,
    Actor,
    get_actor,
    get_db,
)
from app.security.vault import VaultService

router = APIRouter(prefix="/api/v1/vault", tags=["vault"])

ALLOWED_TYPES = {"name", "phone"}


class TokenizeRequest(BaseModel):
    type: str = Field(..., description="字段类型：name | phone")
    value: str = Field(..., min_length=1, description="明文值（仅服务端内存，绝不落库）")


class TokenizeResponse(BaseModel):
    token: str
    type: str
    masked: str


class DetokenizeRequest(BaseModel):
    token: str = Field(..., min_length=1)
    reason: str = Field("", description="查看理由（必填，写入审计）")


class DetokenizeResponse(BaseModel):
    value: str
    masked: str


def _vault(request: Request) -> VaultService:
    return request.app.state.vault


@router.post("/tokenize", response_model=TokenizeResponse)
def tokenize(
    body: TokenizeRequest,
    request: Request,
    actor: Actor = Depends(get_actor),
    db=Depends(get_db),
):
    """把姓名 / 手机号收进保险箱，返回 token（真实值不落库）。"""
    if actor.role not in {ROLE_RECRUITER, ROLE_STATION_MANAGER, ROLE_OPERATIONS, ROLE_ADMIN}:
        raise HTTPException(status_code=403, detail={"code": "forbidden", "message": "无权使用保险箱"})
    if body.type not in ALLOWED_TYPES:
        raise HTTPException(status_code=422, detail={"code": "invalid_type", "message": "type 仅支持 name / phone"})
    result = _vault(request).tokenize(body.type, body.value)
    record_audit(
        db,
        action=ACTION_VAULT_TOKENIZE,
        actor_type="employee",
        actor_id=actor.actor_id,
        target_type="vault",
        target_id=result["token"],
        detail={"type": body.type},
    )
    return result


@router.post("/detokenize", response_model=DetokenizeResponse)
def detokenize(
    body: DetokenizeRequest,
    request: Request,
    actor: Actor = Depends(get_actor),
    db=Depends(get_db),
):
    """取回明文：无权限或未写理由都会被拒，两种情况都写审计。"""
    reason = (body.reason or "").strip()

    # 未写理由 ⇒ 拒绝 + 审计（不泄露明文）
    if not reason:
        record_audit(
            db,
            action=ACTION_VAULT_DETOKENIZE_DENIED,
            actor_type="employee",
            actor_id=actor.actor_id,
            target_type="vault",
            target_id=body.token,
            detail={"reason": "missing_reason"},
        )
        raise HTTPException(status_code=422, detail={"code": "reason_required", "message": "detokenize 必须填写理由"})

    # 无权限 ⇒ 拒绝 + 审计（不泄露明文）
    if not actor.can_full_info():
        record_audit(
            db,
            action=ACTION_VAULT_DETOKENIZE_DENIED,
            actor_type="employee",
            actor_id=actor.actor_id,
            target_type="vault",
            target_id=body.token,
            detail={"reason": "forbidden", "given_reason": reason},
        )
        raise HTTPException(status_code=403, detail={"code": "forbidden", "message": "无权限查看完整信息（需审批）"})

    try:
        value = _vault(request).detokenize(body.token)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail={"code": "token_not_found", "message": str(exc)}) from exc

    record_audit(
        db,
        action=ACTION_VAULT_DETOKENIZE,
        actor_type="employee",
        actor_id=actor.actor_id,
        target_type="vault",
        target_id=body.token,
        detail={"reason": reason},
    )
    from app.security.vault import mask_value

    # 按 token 类型取回掩码（从保险箱条目读 field_type）
    masked = _mask_of(_vault(request), body.token)
    return {"value": value, "masked": masked}


def _mask_of(vault: VaultService, token: str) -> str:
    from app.security.models import VaultEntry

    with vault.session_factory() as session:
        entry = session.query(VaultEntry).filter(VaultEntry.token == token).first()
        return entry.masked_value if entry else ""
