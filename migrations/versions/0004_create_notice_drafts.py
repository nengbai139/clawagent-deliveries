"""创建 notice_drafts 表（S5-OPS-022 订阅消息与站内通知 L2 草稿）

Revision ID: 0004_notice_drafts
Revises: 0003_audit_logs
Create Date: 2026-12-09

产出为 L2 草稿，进入复核队列；真正的推送由通知模块在主管批准后人工触发。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0004_notice_drafts"
down_revision = "0003_audit_logs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "notice_drafts",
        sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("site_id", sa.String(length=36), nullable=True),
        sa.Column("feature_code", sa.String(length=64), nullable=False),
        sa.Column("template_key", sa.String(length=64), nullable=False),
        sa.Column("notification_type", sa.String(length=32), nullable=False),
        sa.Column("channel", sa.String(length=32), nullable=False),
        sa.Column("subscription_template_id", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=128), nullable=True),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("action_text", sa.String(length=16), nullable=True),
        sa.Column("subscription_fields_json", sa.Text(), nullable=True),
        sa.Column("fact_fields_json", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_notice_drafts_org_id", "notice_drafts", ["org_id"])
    op.create_index("ix_notice_drafts_feature_code", "notice_drafts", ["feature_code"])
    op.create_index("ix_notice_drafts_template_key", "notice_drafts", ["template_key"])
    op.create_index(
        "ix_notice_drafts_notification_type", "notice_drafts", ["notification_type"]
    )
    op.create_index("ix_notice_drafts_status", "notice_drafts", ["status"])


def downgrade() -> None:
    op.drop_index("ix_notice_drafts_status", table_name="notice_drafts")
    op.drop_index("ix_notice_drafts_notification_type", table_name="notice_drafts")
    op.drop_index("ix_notice_drafts_template_key", table_name="notice_drafts")
    op.drop_index("ix_notice_drafts_feature_code", table_name="notice_drafts")
    op.drop_index("ix_notice_drafts_org_id", table_name="notice_drafts")
    op.drop_table("notice_drafts")
