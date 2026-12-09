"""同意与权利请求：同意版本 / 时间 / 渠道，查看 / 更正 / 删除 / 副本下载的处理接口与时限跟踪。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.security.models import Candidate, ConsentRecord, RightsRequest

REQUEST_TYPES = {"view", "correct", "delete", "copy"}
STATUS_PENDING = "pending"
STATUS_COMPLETED = "completed"
STATUS_REJECTED = "rejected"
STATUS_EXPIRED = "expired"

# 权利请求法定默认时限（可被环境变量覆盖，见 app/security/config.py）
DEFAULT_DUE_DAYS = 30


def record_consent(
    db: Session,
    *,
    candidate_id: str,
    consent_version: str,
    channel: str,
    org_id: str = "org-001",
    site_id: str | None = None,
    consent_at: datetime | None = None,
) -> ConsentRecord:
    consent_at = consent_at or datetime.now(timezone.utc)
    rec = ConsentRecord(
        org_id=org_id,
        site_id=site_id,
        candidate_id=candidate_id,
        consent_version=consent_version,
        consent_channel=channel,
        consent_at=consent_at,
        status="active",
        created_by="system",
    )
    db.add(rec)
    # 同步候选人上的同意版本 / 时间（契约字段）
    candidate = db.get(Candidate, candidate_id)
    if candidate is not None:
        candidate.consent_version = consent_version
        candidate.consent_at = consent_at
    db.commit()
    return rec


def create_rights_request(
    db: Session,
    *,
    candidate_id: str,
    request_type: str,
    due_days: int = DEFAULT_DUE_DAYS,
    org_id: str = "org-001",
    site_id: str | None = None,
    now: datetime | None = None,
) -> RightsRequest:
    if request_type not in REQUEST_TYPES:
        raise ValueError(f"未知权利请求类型：{request_type}")
    now = now or datetime.now(timezone.utc)
    req = RightsRequest(
        org_id=org_id,
        site_id=site_id,
        candidate_id=candidate_id,
        request_type=request_type,
        status=STATUS_PENDING,
        due_at=now + timedelta(days=due_days),
        created_by="system",
    )
    db.add(req)
    db.commit()
    return req


def complete_rights_request(
    db: Session,
    request_id: str,
    *,
    status: str = STATUS_COMPLETED,
    detail: str | None = None,
    now: datetime | None = None,
) -> RightsRequest:
    now = now or datetime.now(timezone.utc)
    req = db.get(RightsRequest, request_id)
    if req is None:
        raise LookupError("权利请求不存在")
    req.status = status
    req.completed_at = now
    if detail:
        req.detail = detail
    db.commit()
    return req


def list_expired_requests(db: Session, now: datetime | None = None) -> list[RightsRequest]:
    now = now or datetime.now(timezone.utc)
    rows = db.execute(
        select(RightsRequest).where(
            RightsRequest.status == STATUS_PENDING,
            RightsRequest.due_at.is_not(None),
            RightsRequest.due_at < now,
        )
    ).scalars().all()
    for req in rows:
        req.status = STATUS_EXPIRED
    db.commit()
    return list(rows)


def export_consent_history(db: Session, candidate_id: str) -> list[dict]:
    """供副本下载：导出某候选人的同意历史（结构化、可复核）。"""
    rows = db.execute(
        select(ConsentRecord)
        .where(ConsentRecord.candidate_id == candidate_id)
        .order_by(ConsentRecord.consent_at)
    ).scalars().all()
    return [
        {
            "version": r.consent_version,
            "channel": r.consent_channel,
            "consent_at": r.consent_at.isoformat() if r.consent_at else None,
            "status": r.status,
        }
        for r in rows
    ]
