"""创建 CRM 会籍相关表（S2-CRM-043 会籍档位变更轨迹）

Revision ID: 0004_crm_memberships
Revises: 0003_audit_logs
Create Date: 2026-11-30

⚠️ **本迁移刻意不建 `crm_change_log`**（任务书要求）：
   `crm_change_log` 由「**企业变更历史**」工单提供（表 + `record_change(...)`）。
   未合入时，本单在 `app/crm/change_log.py` 里放了一个**同签名的桩**
   （独立 metadata ⇒ 不进这条迁移链 ⇒ 两边不会抢同一张表）；
   对方工单合入后 ⇒ 删掉那个桩文件 ⇒ 本迁移**不用改**。

⚠️ **也刻意不建「时间轴表」**：时间轴由 `crm_change_log` 推导
   （见 `app/crm/membership_timeline.py`）⇒ 不另建事件表。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0004_crm_memberships"
down_revision = "0003_audit_logs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "crm_companies",
        sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("site_id", sa.String(length=36), nullable=True),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("credit_code", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_crm_companies_org_id", "crm_companies", ["org_id"])

    op.create_table(
        "crm_memberships",
        sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("site_id", sa.String(length=36), nullable=True),
        sa.Column("company_id", sa.String(length=36), nullable=False),
        # ↓↓↓ 本单注册跟踪的 10 个字段 ↓↓↓
        sa.Column("tier", sa.String(length=16), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("seat_count", sa.Integer(), nullable=False),
        sa.Column("annual_fee_fen", sa.BigInteger(), nullable=False),
        sa.Column("contract_id", sa.String(length=64), nullable=True),
        sa.Column("renewal_of_id", sa.String(length=36), nullable=True),
        sa.Column("terminated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("terminate_reason", sa.String(length=255), nullable=True),
        # ↑↑↑ 10 个跟踪字段 ↑↑↑
        sa.Column("merged_into_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["company_id"], ["crm_companies.id"], name="fk_crm_memberships_company_id"
        ),
        sa.ForeignKeyConstraint(
            ["renewal_of_id"],
            ["crm_memberships.id"],
            name="fk_crm_memberships_renewal_of_id",
        ),
        sa.ForeignKeyConstraint(
            ["merged_into_id"],
            ["crm_memberships.id"],
            name="fk_crm_memberships_merged_into_id",
        ),
    )
    op.create_index("ix_crm_memberships_org_id", "crm_memberships", ["org_id"])
    op.create_index("ix_crm_memberships_company_id", "crm_memberships", ["company_id"])
    op.create_index("ix_crm_memberships_tier", "crm_memberships", ["tier"])
    op.create_index("ix_crm_memberships_status", "crm_memberships", ["status"])
    op.create_index(
        "ix_crm_memberships_renewal_of_id", "crm_memberships", ["renewal_of_id"]
    )
    op.create_index(
        "ix_crm_memberships_merged_into_id", "crm_memberships", ["merged_into_id"]
    )
    # 企业时间轴按 (company_id, tier) 取会籍 ⇒ 复合索引
    op.create_index(
        "ix_crm_memberships_company_tier",
        "crm_memberships",
        ["company_id", "tier"],
    )


def downgrade() -> None:
    op.drop_index("ix_crm_memberships_company_tier", table_name="crm_memberships")
    op.drop_index("ix_crm_memberships_merged_into_id", table_name="crm_memberships")
    op.drop_index("ix_crm_memberships_renewal_of_id", table_name="crm_memberships")
    op.drop_index("ix_crm_memberships_status", table_name="crm_memberships")
    op.drop_index("ix_crm_memberships_tier", table_name="crm_memberships")
    op.drop_index("ix_crm_memberships_company_id", table_name="crm_memberships")
    op.drop_index("ix_crm_memberships_org_id", table_name="crm_memberships")
    op.drop_table("crm_memberships")
    op.drop_index("ix_crm_companies_org_id", table_name="crm_companies")
    op.drop_table("crm_companies")
