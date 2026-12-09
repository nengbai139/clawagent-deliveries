"""验收标准 5：时间快进后到期删除 / 匿名化并留删除记录；撤回同意立即删除。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from freezegun import freeze_time
from sqlalchemy import select

from app.security.config import RetentionConfig
from app.security.models import Candidate, DeletionLog, VaultEntry
from app.security.retention import (
    REASON_CONSENT_WITHDRAWAL,
    REASON_EXPIRY,
    run_cleanup,
    withdraw_consent,
)
from app.security.vault import VaultService

NOW = datetime(2026, 12, 9, 12, 0, 0, tzinfo=timezone.utc)


def _make_candidate(session_factory, vault, *, station_id="st-1", status="new", created_at, retention_until=None, birth_ym="1995-06"):
    token = vault.tokenize("name", "王小明")["token"]
    phone = vault.tokenize("phone", "13800138000")["token"]
    with session_factory() as session:
        c = Candidate(
            org_id="org-001",
            station_id=station_id,
            name_token=token,
            phone_token=phone,
            birth_ym=birth_ym,
            area_text="北京市朝阳区",
            start_text="我想找一份兼职",
            experience_text="跑过外卖两年",
            status=status,
            retention_until=retention_until,
            created_at=created_at,
        )
        session.add(c)
        session.commit()
        return c.id


@freeze_time("2026-12-09 12:00:00")
def test_cleanup_deletes_expired_and_logs(session_factory, kms):
    vault = VaultService(kms, session_factory)
    cid = _make_candidate(
        session_factory, vault,
        created_at=NOW - timedelta(days=100),
        retention_until=NOW - timedelta(days=1),
    )

    with session_factory() as session:
        stats = run_cleanup(session, config=RetentionConfig(), now=NOW)
    assert stats["expired"] == 1

    with session_factory() as session:
        candidate = session.get(Candidate, cid)
        assert candidate.name_token is None
        assert candidate.phone_token is None
        # 保险箱明文已删
        assert session.query(VaultEntry).count() == 0
        # 删除留记录
        log = session.execute(
            select(DeletionLog).where(DeletionLog.target_id == cid)
        ).scalar_one_or_none()
        assert log is not None
        assert log.reason == REASON_EXPIRY


@freeze_time("2026-12-09 12:00:00")
def test_withdraw_consent_deletes_immediately_and_logs(session_factory, kms):
    vault = VaultService(kms, session_factory)
    # retention_until 还很远 ⇒ 只有撤回同意才会触发删除
    cid = _make_candidate(
        session_factory, vault,
        created_at=NOW - timedelta(days=1),
        retention_until=NOW + timedelta(days=90),
    )

    with session_factory() as session:
        withdraw_consent(session, cid)

    with session_factory() as session:
        candidate = session.get(Candidate, cid)
        assert candidate.name_token is None
        assert candidate.phone_token is None
        log = session.execute(
            select(DeletionLog).where(DeletionLog.target_id == cid)
        ).scalar_one_or_none()
        assert log.reason == REASON_CONSENT_WITHDRAWAL


@freeze_time("2026-12-09 12:00:00")
def test_minor_deleted_within_24_hours(session_factory, kms):
    vault = VaultService(kms, session_factory)
    cid = _make_candidate(
        session_factory, vault,
        created_at=NOW - timedelta(hours=30),
        birth_ym="2012-01",  # 未成年人
    )
    with session_factory() as session:
        stats = run_cleanup(session, config=RetentionConfig(), now=NOW)
    assert stats["minor"] == 1
    with session_factory() as session:
        log = session.execute(
            select(DeletionLog).where(DeletionLog.target_id == cid)
        ).scalar_one_or_none()
        assert log.reason == "minor"
