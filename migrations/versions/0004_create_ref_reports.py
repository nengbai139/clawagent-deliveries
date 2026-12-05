"""创建报备相关表（S6-REF-007 报备提交、撤回与进度查询接口）

Revision ID: 0004_ref_reports
Revises: 0003_audit_logs
Create Date: 2026-11-30

三张表：ref_reporters（报备方）、ref_reports（一条报备）、ref_report_events（状态时间线）。
⚠️ 表结构必须与 `app/ref/models.py` **完全一致**（`tests/iam/test_migrations_match_models.py`
   会逐列比对：类型、可空性、索引、唯一约束、外键）。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0004_ref_reports"
down_revision = "0003_audit_logs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ref_reporters",
        sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("site_id", sa.String(length=36), nullable=True),
        sa.Column("iam_subject", sa.String(length=128), nullable=False),
        sa.Column("reporter_type", sa.String(length=16), nullable=False),
        sa.Column("display_name", sa.String(length=64), nullable=True),
        sa.Column("agreed_rules_version", sa.String(length=32), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_ref_reporters_org_id", "ref_reporters", ["org_id"])
    op.create_index(
        "ix_ref_reporters_iam_subject", "ref_reporters", ["iam_subject"], unique=True
    )
    op.create_index("ix_ref_reporters_reporter_type", "ref_reporters", ["reporter_type"])

    op.create_table(
        "ref_reports",
        sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("site_id", sa.String(length=36), nullable=True),
        sa.Column(
            "reporter_id",
            sa.String(length=36),
            sa.ForeignKey("ref_reporters.id"),
            nullable=False,
        ),
        sa.Column("customer_name", sa.String(length=128), nullable=False),
        sa.Column("customer_uscc", sa.String(length=32), nullable=True),
        sa.Column("customer_key", sa.String(length=128), nullable=False),
        sa.Column("contact_name", sa.String(length=64), nullable=False),
        sa.Column("contact_mobile", sa.String(length=32), nullable=False),
        sa.Column("intended_product", sa.String(length=64), nullable=False),
        sa.Column("remark", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("reason_code", sa.String(length=64), nullable=True),
        sa.Column("rules_version", sa.String(length=32), nullable=True),
        sa.Column("protection_period_end_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("converted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reward_status", sa.String(length=16), nullable=False),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_ref_reports_org_id", "ref_reports", ["org_id"])
    op.create_index("ix_ref_reports_reporter_id", "ref_reports", ["reporter_id"])
    op.create_index("ix_ref_reports_customer_key", "ref_reports", ["customer_key"])
    op.create_index("ix_ref_reports_status", "ref_reports", ["status"])
    op.create_index("ix_ref_reports_submitted_at", "ref_reports", ["submitted_at"])

    op.create_table(
        "ref_report_events",
        sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("site_id", sa.String(length=36), nullable=True),
        sa.Column("report_id", sa.String(length=36), nullable=False),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("from_status", sa.String(length=16), nullable=True),
        sa.Column("to_status", sa.String(length=16), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_ref_report_events_org_id", "ref_report_events", ["org_id"])
    op.create_index("ix_ref_report_events_report_id", "ref_report_events", ["report_id"])
    op.create_index("ix_ref_report_events_event_type", "ref_report_events", ["event_type"])


def downgrade() -> None:
    op.drop_index("ix_ref_report_events_event_type", table_name="ref_report_events")
    op.drop_index("ix_ref_report_events_report_id", table_name="ref_report_events")
    op.drop_index("ix_ref_report_events_org_id", table_name="ref_report_events")
    op.drop_table("ref_report_events")

    op.drop_index("ix_ref_reports_submitted_at", table_name="ref_reports")
    op.drop_index("ix_ref_reports_status", table_name="ref_reports")
    op.drop_index("ix_ref_reports_customer_key", table_name="ref_reports")
    op.drop_index("ix_ref_reports_reporter_id", table_name="ref_reports")
    op.drop_index("ix_ref_reports_org_id", table_name="ref_reports")
    op.drop_table("ref_reports")

    op.drop_index("ix_ref_reporters_reporter_type", table_name="ref_reporters")
    op.drop_index("ix_ref_reporters_iam_subject", table_name="ref_reporters")
    op.drop_index("ix_ref_reporters_org_id", table_name="ref_reporters")
    op.drop_table("ref_reporters")
