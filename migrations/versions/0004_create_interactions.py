"""创建 contacts 占位表与 interactions 互动表（S2-CRM-028 互动时间线列表）

Revision ID: 0004_interactions
Revises: 0003_audit_logs
Create Date: 2026-12-09

- summary 列在 PostgreSQL 上建 pg_trgm GIN 索引（ILIKE '%关键字%' 走三元组）；
  该索引**只在 PostgreSQL 建**（SQLite 不支持 GIN / gin_trgm_ops），
  迁移在 SQLite 上会自动跳过 ⇒ 与模型侧的指纹测试保持同步。
- 主分页索引 = (org_id, company_id, occurred_at, id)，并补齐 contact / owner /
  lead / opportunity 查询索引；查询按 (occurred_at DESC, id DESC) 排序，
  PostgreSQL 对普通 btree 支持反向扫描。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0004_interactions"
down_revision = "0003_audit_logs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "contacts",
        sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("site_id", sa.String(length=36), nullable=True),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("merged_into_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_contacts_org_id", "contacts", ["org_id"])

    op.create_table(
        "interactions",
        sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("site_id", sa.String(length=36), nullable=True),
        sa.Column("company_id", sa.String(length=36), nullable=True),
        sa.Column("contact_id", sa.String(length=36), nullable=True),
        sa.Column("contact_name", sa.String(length=128), nullable=True),
        sa.Column("type", sa.String(length=32), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=True),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("next_action", sa.Text(), nullable=True),
        sa.Column("next_action_due", sa.DateTime(timezone=True), nullable=True),
        sa.Column("owner_user_id", sa.String(length=36), nullable=True),
        sa.Column("lead_id", sa.String(length=36), nullable=True),
        sa.Column("opportunity_id", sa.String(length=36), nullable=True),
        sa.Column("source", sa.String(length=64), nullable=True),
        sa.Column("merged_into_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_index(
        "ix_interactions_org_company_occurred_id",
        "interactions",
        ["org_id", "company_id", "occurred_at", "id"],
    )
    op.create_index(
        "ix_interactions_org_contact_occurred_id",
        "interactions",
        ["org_id", "contact_id", "occurred_at", "id"],
    )
    op.create_index(
        "ix_interactions_org_owner_occurred_id",
        "interactions",
        ["org_id", "owner_user_id", "occurred_at", "id"],
    )
    op.create_index(
        "ix_interactions_org_lead_occurred_id",
        "interactions",
        ["org_id", "lead_id", "occurred_at", "id"],
    )
    op.create_index(
        "ix_interactions_org_opportunity_occurred_id",
        "interactions",
        ["org_id", "opportunity_id", "occurred_at", "id"],
    )
    op.create_index(
        "ix_interactions_org_occurred_id",
        "interactions",
        ["org_id", "occurred_at", "id"],
    )

    # 三元组 GIN 索引：只建在 PostgreSQL 上（SQLite 不支持，跳过以保持
    # tests/iam/test_migrations_match_models.py 在 SQLite 上的指纹一致）。
    if op.get_bind().dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
        op.execute(
            "CREATE INDEX ix_interactions_summary_trgm "
            "ON interactions USING GIN (summary gin_trgm_ops)"
        )


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP INDEX IF EXISTS ix_interactions_summary_trgm")

    op.drop_index("ix_interactions_org_occurred_id", table_name="interactions")
    op.drop_index(
        "ix_interactions_org_opportunity_occurred_id", table_name="interactions"
    )
    op.drop_index("ix_interactions_org_lead_occurred_id", table_name="interactions")
    op.drop_index("ix_interactions_org_owner_occurred_id", table_name="interactions")
    op.drop_index("ix_interactions_org_contact_occurred_id", table_name="interactions")
    op.drop_index("ix_interactions_org_company_occurred_id", table_name="interactions")
    op.drop_table("interactions")

    op.drop_index("ix_contacts_org_id", table_name="contacts")
    op.drop_table("contacts")
