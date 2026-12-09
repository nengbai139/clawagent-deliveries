"""保留与删除：按字段配置的保留期到期自动删除 / 匿名化，删除留记录。

口径：
- 未录用候选人默认保留 90 天（`RetentionConfig.not_hired_days`）；
- 对话原文保留 30 天（`RetentionConfig.conversation_days`）；
- 未成年人信息 24 小时内删除（`RetentionConfig.minor_hours`）；
- 撤回同意立即删除；到期边界按当天 00:00 判定。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.security.config import RetentionConfig
from app.security.models import Candidate, DeletionLog, VaultEntry

REASON_EXPIRY = "expiry"
REASON_CONSENT_WITHDRAWAL = "consent_withdrawal"
REASON_MINOR = "minor"
REASON_MANUAL = "manual"

# 未录用（不触发 90 天默认保留）的状态：new / collecting / complete / rejected 等
NOT_HIRED_STATUSES = {"new", "collecting", "complete", "rejected"}


def _as_aware(dt: datetime | None) -> datetime | None:
    """SQLite 会把 tz 存成 naive ⇒ 比较前统一按 UTC 补齐。"""
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _purge_candidate(db: Session, candidate: Candidate, reason: str, detail: str) -> None:
    """删除候选人的保险箱明文 + 匿名化候选人表字段，并写删除记录。"""
    # 1) 删除保险箱里的真实值（姓名 / 手机号密文）
    for token in (candidate.name_token, candidate.phone_token):
        if token:
            entry = db.execute(
                select(VaultEntry).where(VaultEntry.token == token)
            ).scalar_one_or_none()
            if entry is not None:
                db.delete(entry)
    # 2) 候选人表只留 token 引用，敏感字段匿名化 / 清空
    candidate.name_token = None
    candidate.phone_token = None
    candidate.birth_ym = None
    candidate.area_text = "[已删除]"
    candidate.start_text = "[已删除]"
    candidate.experience_text = "[已删除]"
    candidate.status = "rejected"
    # 3) 留痕
    db.add(DeletionLog(
        org_id=candidate.org_id,
        site_id=candidate.site_id,
        target_type="candidate",
        target_id=candidate.id,
        reason=reason,
        detail=detail,
        purged_at=datetime.now(timezone.utc),
        created_by="system",
    ))
    db.commit()


def withdraw_consent(db: Session, candidate_id: str) -> Candidate:
    """撤回同意 ⇒ 立即删除（不等到期）。"""
    candidate = db.execute(
        select(Candidate).where(Candidate.id == candidate_id)
    ).scalar_one_or_none()
    if candidate is None:
        raise LookupError("候选人不存在")
    _purge_candidate(db, candidate, REASON_CONSENT_WITHDRAWAL, "撤回同意，立即删除")
    from app.security.models import ConsentRecord

    records = db.execute(
        select(ConsentRecord).where(ConsentRecord.candidate_id == candidate_id)
    ).scalars().all()
    for rec in records:
        rec.status = "withdrawn"
        rec.withdrawn_at = datetime.now(timezone.utc)
    db.commit()
    return candidate


def run_cleanup(
    db: Session,
    *,
    config: RetentionConfig | None = None,
    now: datetime | None = None,
) -> dict:
    """到期清理任务：到期删除 / 匿名化并留删除记录。返回处理统计。

    - 未录用且 retention_until 已过（含当天 00:00）⇒ 删除 / 匿名化；
    - 未成年人（birth_ym 距今不满 18 年且已过 24 小时）⇒ 删除；
    - 对话原文（start_text / experience_text 视为对话采集的原文）按 30 天匿名化。
    """
    config = config or RetentionConfig.from_env()
    now = now or datetime.now(timezone.utc)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)

    stats = {"expired": 0, "minor": 0, "conversation": 0}

    # 1) 到期删除 / 匿名化（未录用默认 90 天，按 retention_until 判定）
    candidates = db.execute(
        select(Candidate).where(Candidate.retention_until.is_not(None))
    ).scalars().all()
    candidates = [c for c in candidates if _as_aware(c.retention_until) <= today]
    for candidate in candidates:
        _purge_candidate(db, candidate, REASON_EXPIRY, f"保留期到期，retention_until={candidate.retention_until}")
        stats["expired"] += 1

    # 2) 未成年人（出生年月距今不满 18 年）⇒ 24 小时内删除
    minor_before = now - timedelta(hours=config.minor_hours)
    minors = db.execute(select(Candidate)).scalars().all()
    for candidate in minors:
        if candidate.deleted_at is not None:
            continue
        if _is_minor(candidate.birth_ym, now) and _as_aware(candidate.created_at) <= minor_before:
            _purge_candidate(db, candidate, REASON_MINOR, f"未成年人信息超过 {config.minor_hours} 小时")
            stats["minor"] += 1

    # 3) 对话原文匿名化（30 天）
    conv_before = now - timedelta(days=config.conversation_days)
    for candidate in db.execute(select(Candidate)).scalars().all():
        if _as_aware(candidate.created_at) <= conv_before and (
            candidate.start_text not in (None, "[已删除]")
            or candidate.experience_text not in (None, "[已删除]")
        ):
            candidate.start_text = "[已匿名化]"
            candidate.experience_text = "[已匿名化]"
            db.add(DeletionLog(
                org_id=candidate.org_id,
                site_id=candidate.site_id,
                target_type="conversation",
                target_id=candidate.id,
                reason=REASON_EXPIRY,
                detail=f"对话原文超过 {config.conversation_days} 天，已匿名化",
                purged_at=now,
                created_by="system",
            ))
            stats["conversation"] += 1
    db.commit()
    return stats


def _is_minor(birth_ym: str | None, now: datetime) -> bool:
    """出生年月（YYYY-MM）距今不满 18 年 ⇒ 未成年人。"""
    if not birth_ym:
        return False
    try:
        year, month = birth_ym.split("-")
        birth = datetime(int(year), int(month), 1, tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return False
    eighteen = birth + timedelta(days=365 * 18 + 5)  # 近似：18 年 + 闰日余量
    return now < eighteen


def compute_retention_until(
    status: str,
    *,
    consent_at: datetime | None = None,
    config: RetentionConfig | None = None,
    now: datetime | None = None,
) -> datetime | None:
    """按状态算保留期到期时间；已录用 / 已约面等不设到期（人工确认后另议）。"""
    config = config or RetentionConfig.from_env()
    now = now or datetime.now(timezone.utc)
    if status in NOT_HIRED_STATUSES:
        base = consent_at or now
        return base + timedelta(days=config.not_hired_days)
    return None
