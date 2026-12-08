"""创建 CRM 核心对象表（企业 360 概览聚合的 8 类对象）

Revision ID: 0004_crm_core_objects
Revises: 0003_audit_logs
Create Date: 2026-12-08

⚠️ **为什么这 8 张表必须有迁移**（客户统一技术约定：表结构由 Alembic 迁移链决定，
   不是由应用启动时的 create_all 决定）：本单要跑「全新空库 + alembic upgrade head」
   的验收 ⇒ ⇒ 表必须由迁移链建出来。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0004_crm_core_objects"
down_revision = "0003_audit_logs"
branch_labels = None
depends_on = None

# 8 张表的统一约定字段（id/org_id/site_id/created_at/created_by/updated_at/deleted_at）
_AUDIT_COLUMNS = (
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("created_by", sa.String(length=36), nullable=True),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
)


def _common(table: str, company_fk: bool = True) -> list:
    cols = [
        sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("site_id", sa.String(length=36), nullable=True),
    ]
    if company_fk:
        cols.append(
            sa.Column(
                "company_id",
                sa.String(length=36),
                sa.ForeignKey("crm_companies.id"),
                nullable=False,
            )
        )
    cols.extend(_AUDIT_COLUMNS)
    return cols


def upgrade() -> None:
    # ── 企业 ──────────────────────────────────────────────────────────
    op.create_table(
        "crm_companies",
        sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("site_id", sa.String(length=36), nullable=True),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("lifecycle_status", sa.String(length=32), nullable=False),
        sa.Column("health_score", sa.Integer(), nullable=True),
        sa.Column("health_score_at", sa.DateTime(timezone=True), nullable=True),
        *_AUDIT_COLUMNS,
    )
    op.create_index("ix_crm_companies_org_id", "crm_companies", ["org_id"])
    op.create_index("ix_crm_companies_site_id", "crm_companies", ["site_id"])
    op.create_index(
        "ix_crm_companies_lifecycle_status", "crm_companies", ["lifecycle_status"]
    )

    # ── 联系人 ────────────────────────────────────────────────────────
    op.create_table(
        "crm_contacts",
        *_common("crm_contacts"),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=64), nullable=True),
        sa.Column("mobile", sa.String(length=32), nullable=True),
        sa.Column("is_primary", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_crm_contacts_org_id", "crm_contacts", ["org_id"])
    op.create_index("ix_crm_contacts_site_id", "crm_contacts", ["site_id"])
    op.create_index("ix_crm_contacts_company_id", "crm_contacts", ["company_id"])

    # ── 会籍 ──────────────────────────────────────────────────────────
    op.create_table(
        "crm_memberships",
        *_common("crm_memberships"),
        sa.Column("tier", sa.String(length=32), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
    )
    op.create_index("ix_crm_memberships_org_id", "crm_memberships", ["org_id"])
    op.create_index("ix_crm_memberships_site_id", "crm_memberships", ["site_id"])
    op.create_index("ix_crm_memberships_company_id", "crm_memberships", ["company_id"])
    op.create_index("ix_crm_memberships_status", "crm_memberships", ["status"])

    # ── 互动 ──────────────────────────────────────────────────────────
    op.create_table(
        "crm_interactions",
        *_common("crm_interactions"),
        sa.Column("type", sa.String(length=32), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
    )
    op.create_index("ix_crm_interactions_org_id", "crm_interactions", ["org_id"])
    op.create_index("ix_crm_interactions_site_id", "crm_interactions", ["site_id"])
    op.create_index("ix_crm_interactions_company_id", "crm_interactions", ["company_id"])
    op.create_index(
        "ix_crm_interactions_occurred_at", "crm_interactions", ["occurred_at"]
    )

    # ── 线索 ──────────────────────────────────────────────────────────
    op.create_table(
        "crm_leads",
        *_common("crm_leads"),
        sa.Column("title", sa.String(length=128), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("amount_fen", sa.Integer(), nullable=True),
    )
    op.create_index("ix_crm_leads_org_id", "crm_leads", ["org_id"])
    op.create_index("ix_crm_leads_site_id", "crm_leads", ["site_id"])
    op.create_index("ix_crm_leads_company_id", "crm_leads", ["company_id"])
    op.create_index("ix_crm_leads_status", "crm_leads", ["status"])

    # ── 商机 ──────────────────────────────────────────────────────────
    op.create_table(
        "crm_opportunities",
        *_common("crm_opportunities"),
        sa.Column("name", sa.String(length=128), nullable=True),
        sa.Column("stage", sa.String(length=16), nullable=False),
        sa.Column("expected_first_year_amount_fen", sa.Integer(), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_crm_opportunities_org_id", "crm_opportunities", ["org_id"])
    op.create_index("ix_crm_opportunities_site_id", "crm_opportunities", ["site_id"])
    op.create_index("ix_crm_opportunities_company_id", "crm_opportunities", ["company_id"])
    op.create_index("ix_crm_opportunities_stage", "crm_opportunities", ["stage"])

    # ── 合同 ──────────────────────────────────────────────────────────
    op.create_table(
        "crm_contracts",
        *_common("crm_contracts"),
        sa.Column("contract_no", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("amount_fen", sa.Integer(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
    )
    op.create_index("ix_crm_contracts_org_id", "crm_contracts", ["org_id"])
    op.create_index("ix_crm_contracts_site_id", "crm_contracts", ["site_id"])
    op.create_index("ix_crm_contracts_company_id", "crm_contracts", ["company_id"])
    op.create_index("ix_crm_contracts_status", "crm_contracts", ["status"])

    # ── 付款 ──────────────────────────────────────────────────────────
    op.create_table(
        "crm_payments",
        *_common("crm_payments"),
        sa.Column("period_no", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("amount_fen", sa.Integer(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_crm_payments_org_id", "crm_payments", ["org_id"])
    op.create_index("ix_crm_payments_site_id", "crm_payments", ["site_id"])
    op.create_index("ix_crm_payments_company_id", "crm_payments", ["company_id"])
    op.create_index("ix_crm_payments_status", "crm_payments", ["status"])
    op.create_index("ix_crm_payments_due_date", "crm_payments", ["due_date"])


def downgrade() -> None:
    op.drop_index("ix_crm_payments_due_date", table_name="crm_payments")
    op.drop_index("ix_crm_payments_status", table_name="crm_payments")
    op.drop_index("ix_crm_payments_company_id", table_name="crm_payments")
    op.drop_index("ix_crm_payments_site_id", table_name="crm_payments")
    op.drop_index("ix_crm_payments_org_id", table_name="crm_payments")
    op.drop_table("crm_payments")

    op.drop_index("ix_crm_contracts_status", table_name="crm_contracts")
    op.drop_index("ix_crm_contracts_company_id", table_name="crm_contracts")
    op.drop_index("ix_crm_contracts_site_id", table_name="crm_contracts")
    op.drop_index("ix_crm_contracts_org_id", table_name="crm_contracts")
    op.drop_table("crm_contracts")

    op.drop_index("ix_crm_opportunities_stage", table_name="crm_opportunities")
    op.drop_index("ix_crm_opportunities_company_id", table_name="crm_opportunities")
    op.drop_index("ix_crm_opportunities_site_id", table_name="crm_opportunities")
    op.drop_index("ix_crm_opportunities_org_id", table_name="crm_opportunities")
    op.drop_table("crm_opportunities")

    op.drop_index("ix_crm_leads_status", table_name="crm_leads")
    op.drop_index("ix_crm_leads_company_id", table_name="crm_leads")
    op.drop_index("ix_crm_leads_site_id", table_name="crm_leads")
    op.drop_index("ix_crm_leads_org_id", table_name="crm_leads")
    op.drop_table("crm_leads")

    op.drop_index("ix_crm_interactions_occurred_at", table_name="crm_interactions")
    op.drop_index("ix_crm_interactions_company_id", table_name="crm_interactions")
    op.drop_index("ix_crm_interactions_site_id", table_name="crm_interactions")
    op.drop_index("ix_crm_interactions_org_id", table_name="crm_interactions")
    op.drop_table("crm_interactions")

    op.drop_index("ix_crm_memberships_status", table_name="crm_memberships")
    op.drop_index("ix_crm_memberships_company_id", table_name="crm_memberships")
    op.drop_index("ix_crm_memberships_site_id", table_name="crm_memberships")
    op.drop_index("ix_crm_memberships_org_id", table_name="crm_memberships")
    op.drop_table("crm_memberships")

    op.drop_index("ix_crm_contacts_company_id", table_name="crm_contacts")
    op.drop_index("ix_crm_contacts_site_id", table_name="crm_contacts")
    op.drop_index("ix_crm_contacts_org_id", table_name="crm_contacts")
    op.drop_table("crm_contacts")

    op.drop_index(
        "ix_crm_companies_lifecycle_status", table_name="crm_companies"
    )
    op.drop_index("ix_crm_companies_site_id", table_name="crm_companies")
    op.drop_index("ix_crm_companies_org_id", table_name="crm_companies")
    op.drop_table("crm_companies")
