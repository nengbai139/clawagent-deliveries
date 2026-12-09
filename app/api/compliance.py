"""数据安全与合规模块的接口：候选人查看 / 导出、撤回同意、权利请求、到期清理。"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.security.audit import (
    ACTION_CANDIDATE_EXPORT,
    ACTION_CANDIDATE_VIEW,
    ACTION_DELETE,
    record_audit,
)
from app.security.consent import create_rights_request
from app.security.rbac import Actor, check_candidate_scope, get_actor, get_db
from app.security.retention import run_cleanup, withdraw_consent
from app.security.models import Candidate, VaultEntry

router = APIRouter(prefix="/api/v1", tags=["compliance"])


def _masked(db: Session, token: str | None) -> str | None:
    if not token:
        return None
    entry = db.execute(select(VaultEntry).where(VaultEntry.token == token)).scalar_one_or_none()
    return entry.masked_value if entry else None


@router.get("/candidates/{candidate_id}")
def view_candidate(
    candidate_id: str,
    request: Request,
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
    _: None = Depends(check_candidate_scope),
):
    """查看候选人（掩码画像）。完整信息（明文）须走 /vault/detokenize。"""
    candidate = db.get(Candidate, candidate_id)
    record_audit(
        db,
        action=ACTION_CANDIDATE_VIEW,
        actor_type="employee",
        actor_id=actor.actor_id,
        target_type="candidate",
        target_id=candidate_id,
        detail={"scope_city": actor.scope_city},
    )
    return {
        "id": candidate.id,
        "name_mask": _masked(db, candidate.name_token),
        "phone_mask": _masked(db, candidate.phone_token),
        "job_type": candidate.job_type,
        "status": candidate.status,
        "station_id": candidate.station_id,
    }


@router.post("/candidates/{candidate_id}/export")
def export_candidate(
    candidate_id: str,
    request: Request,
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
    _: None = Depends(check_candidate_scope),
):
    """导出候选人数据：须审批（或管理员）。"""
    if not actor.can_export():
        record_audit(
            db,
            action=ACTION_CANDIDATE_EXPORT,
            actor_type="employee",
            actor_id=actor.actor_id,
            target_type="candidate",
            target_id=candidate_id,
            detail={"denied": True, "reason": "export_not_approved"},
        )
        raise HTTPException(status_code=403, detail={"code": "export_not_approved", "message": "导出须审批"})
    record_audit(
        db,
        action=ACTION_CANDIDATE_EXPORT,
        actor_type="employee",
        actor_id=actor.actor_id,
        target_type="candidate",
        target_id=candidate_id,
        detail={"denied": False},
    )
    candidate = db.get(Candidate, candidate_id)
    return {"candidate_id": candidate.id, "exported_at": datetime.now(timezone.utc).isoformat()}


class ConsentWithdrawRequest(BaseModel):
    candidate_id: str = Field(..., min_length=1)


@router.post("/consent/withdraw")
def consent_withdraw(
    body: ConsentWithdrawRequest,
    request: Request,
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
):
    """撤回同意 ⇒ 立即删除（留删除记录）。"""
    from app.security.rbac import candidate_in_scope

    if candidate_in_scope(actor, db, body.candidate_id) is None:
        raise HTTPException(status_code=404, detail={"code": "CANDIDATE_NOT_FOUND", "message": "候选人不存在"})
    withdraw_consent(db, body.candidate_id)
    record_audit(
        db,
        action=ACTION_DELETE,
        actor_type="employee",
        actor_id=actor.actor_id,
        target_type="candidate",
        target_id=body.candidate_id,
        detail={"reason": "consent_withdrawal"},
    )
    return {"status": "deleted", "candidate_id": body.candidate_id}


class RightsRequestCreate(BaseModel):
    candidate_id: str = Field(..., min_length=1)
    request_type: str = Field(..., pattern="^(view|correct|delete|copy)$")


@router.post("/rights")
def rights_create(
    body: RightsRequestCreate,
    request: Request,
    db: Session = Depends(get_db),
):
    """创建权利请求（查看 / 更正 / 删除 / 副本下载），带 30 天时限跟踪。"""
    req = create_rights_request(
        db,
        candidate_id=body.candidate_id,
        request_type=body.request_type,
    )
    return {
        "id": req.id,
        "candidate_id": req.candidate_id,
        "request_type": req.request_type,
        "status": req.status,
        "due_at": req.due_at.isoformat() if req.due_at else None,
    }


@router.post("/retention/cleanup")
def retention_cleanup(
    request: Request,
    db: Session = Depends(get_db),
):
    """手动触发到期清理（自动任务 / 脚本也可直接调 run_cleanup）。"""
    stats = run_cleanup(db)
    record_audit(
        db,
        action="retention.cleanup",
        actor_type="system",
        actor_id=None,
        target_type="retention",
        detail=stats,
    )
    return stats
