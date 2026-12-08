"""CRM 测试造数工厂（虚构数据）。"""

from __future__ import annotations

from datetime import datetime

from app.crm.models import Contact, Interaction, new_uuid, utcnow

DEFAULT_ORG = "org-2844"
DEFAULT_USER = "user-001"
DEFAULT_COMPANY = "company-001"


def make_interaction(
    *,
    org_id: str = DEFAULT_ORG,
    company_id: str | None = DEFAULT_COMPANY,
    contact_id: str | None = None,
    contact_name: str | None = None,
    type: str = "meeting",
    occurred_at: datetime | None = None,
    duration_minutes: int | None = 30,
    summary: str = "例行沟通",
    next_action: str | None = None,
    next_action_due: datetime | None = None,
    owner_user_id: str | None = DEFAULT_USER,
    lead_id: str | None = None,
    opportunity_id: str | None = None,
    source: str | None = "manual",
    merged_into_id: str | None = None,
    deleted_at: datetime | None = None,
) -> Interaction:
    return Interaction(
        id=new_uuid(),
        org_id=org_id,
        site_id="site-001",
        company_id=company_id,
        contact_id=contact_id,
        contact_name=contact_name,
        type=type,
        occurred_at=occurred_at or utcnow(),
        duration_minutes=duration_minutes,
        summary=summary,
        next_action=next_action,
        next_action_due=next_action_due,
        owner_user_id=owner_user_id,
        lead_id=lead_id,
        opportunity_id=opportunity_id,
        source=source,
        merged_into_id=merged_into_id,
        created_by="test",
        deleted_at=deleted_at,
    )


def seed_interactions(session_factory, interactions: list[Interaction]) -> list[Interaction]:
    """把一组互动写入库并 refresh（拿到已落库的 id）。"""
    with session_factory() as session:
        session.add_all(interactions)
        session.commit()
        for it in interactions:
            session.refresh(it)
    return interactions


def make_contact(
    *,
    org_id: str = DEFAULT_ORG,
    name: str = "虚构联系人",
    merged_into_id: str | None = None,
    deleted_at: datetime | None = None,
) -> Contact:
    return Contact(
        id=new_uuid(),
        org_id=org_id,
        site_id="site-001",
        name=name,
        merged_into_id=merged_into_id,
        created_by="test",
        deleted_at=deleted_at,
    )
