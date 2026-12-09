"""创建数据安全与合规模块的表（订单 1804 · 任务 5/5）

Revision ID: 0004_security
Revises: 0003_audit_logs
Create Date: 2026-12-09

表：stations / candidates / vault_entries / compliance_audit_logs /
    consent_records / rights_requests / deletion_logs
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0004_security"
down_revision = "0003_audit_logs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "stations",
        sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("site_id", sa.String(length=36), nullable=True),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("city", sa.String(length=32), nullable=False),
        sa.Column("lat", sa.Float(), nullable=True),
        sa.Column("lng", sa.Float(), nullable=True),
        sa.Column("open_quota", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_stations_org_id", "stations", ["org_id"])
    op.create_index("ix_stations_city", "stations", ["city"])

    op.create_table(
        "candidates",
        sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("site_id", sa.String(length=36), nullable=True),
        sa.Column("station_id", sa.String(length=36), nullable=True),
        sa.Column("name_token", sa.String(length=128), nullable=True),
        sa.Column("phone_token", sa.String(length=128), nullable=True),
        sa.Column("birth_ym", sa.String(length=7), nullable=True),
        sa.Column("area_text", sa.Text(), nullable=True),
        sa.Column("job_type", sa.String(length=16), nullable=True),
        sa.Column("has_ebike", sa.Boolean(), nullable=True),
        sa.Column("start_text", sa.Text(), nullable=True),
        sa.Column("experience_text", sa.Text(), nullable=True),
        sa.Column("health_cert", sa.String(length=16), nullable=True),
        sa.Column("source_channel", sa.String(length=32), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("consent_version", sa.String(length=16), nullable=True),
        sa.Column("consent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("retention_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_candidates_org_id", "candidates", ["org_id"])
    op.create_index("ix_candidates_station_id", "candidates", ["station_id"])
    op.create_index("ix_candidates_status", "candidates", ["status"])
    op.create_index("ix_candidates_retention_until", "candidates", ["retention_until"])

    op.create_table(
        "vault_entries",
        sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("site_id", sa.String(length=36), nullable=True),
        sa.Column("token", sa.String(length=128), nullable=False),
        sa.Column("field_type", sa.String(length=16), nullable=False),
        sa.Column("ciphertext", sa.Text(), nullable=False),
        sa.Column("key_version", sa.Integer(), nullable=False),
        sa.Column("masked_value", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_vault_entries_org_id", "vault_entries", ["org_id"])
    op.create_index("ix_vault_entries_field_type", "vault_entries", ["field_type"])
    op.create_index("ix_vault_entries_token", "vault_entries", ["token"], unique=True)

    op.create_table(
        "compliance_audit_logs",
        sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("site_id", sa.String(length=36), nullable=True),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(length=96), nullable=False),
        sa.Column("actor_type", sa.String(length=32), nullable=False),
        sa.Column("actor_id", sa.String(length=64), nullable=True),
        sa.Column("target_type", sa.String(length=64), nullable=True),
        sa.Column("target_id", sa.String(length=128), nullable=True),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("prev_hash", sa.String(length=64), nullable=True),
        sa.Column("row_hash", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_compliance_audit_logs_org_id", "compliance_audit_logs", ["org_id"])
    op.create_index("ix_compliance_audit_logs_action", "compliance_audit_logs", ["action"])
    op.create_index("ix_compliance_audit_logs_seq", "compliance_audit_logs", ["seq"], unique=True)

    op.create_table(
        "consent_records",
        sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("site_id", sa.String(length=36), nullable=True),
        sa.Column("candidate_id", sa.String(length=36), nullable=False),
        sa.Column("consent_version", sa.String(length=16), nullable=False),
        sa.Column("consent_channel", sa.String(length=32), nullable=False),
        sa.Column("consent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_consent_records_org_id", "consent_records", ["org_id"])
    op.create_index("ix_consent_records_candidate_id", "consent_records", ["candidate_id"])

    op.create_table(
        "rights_requests",
        sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("site_id", sa.String(length=36), nullable=True),
        sa.Column("candidate_id", sa.String(length=36), nullable=False),
        sa.Column("request_type", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_rights_requests_org_id", "rights_requests", ["org_id"])
    op.create_index("ix_rights_requests_candidate_id", "rights_requests", ["candidate_id"])

    op.create_table(
        "deletion_logs",
        sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("site_id", sa.String(length=36), nullable=True),
        sa.Column("target_type", sa.String(length=32), nullable=False),
        sa.Column("target_id", sa.String(length=128), nullable=True),
        sa.Column("reason", sa.String(length=32), nullable=False),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("purged_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_deletion_logs_org_id", "deletion_logs", ["org_id"])


def downgrade() -> None:
    op.drop_index("ix_deletion_logs_org_id", table_name="deletion_logs")
    op.drop_table("deletion_logs")

    op.drop_index("ix_rights_requests_candidate_id", table_name="rights_requests")
    op.drop_index("ix_rights_requests_org_id", table_name="rights_requests")
    op.drop_table("rights_requests")

    op.drop_index("ix_consent_records_candidate_id", table_name="consent_records")
    op.drop_index("ix_consent_records_org_id", table_name="consent_records")
    op.drop_table("consent_records")

    op.drop_index("ix_compliance_audit_logs_seq", table_name="compliance_audit_logs")
    op.drop_index("ix_compliance_audit_logs_action", table_name="compliance_audit_logs")
    op.drop_index("ix_compliance_audit_logs_org_id", table_name="compliance_audit_logs")
    op.drop_table("compliance_audit_logs")

    op.drop_index("ix_vault_entries_token", table_name="vault_entries")
    op.drop_index("ix_vault_entries_field_type", table_name="vault_entries")
    op.drop_index("ix_vault_entries_org_id", table_name="vault_entries")
    op.drop_table("vault_entries")

    op.drop_index("ix_candidates_retention_until", table_name="candidates")
    op.drop_index("ix_candidates_status", table_name="candidates")
    op.drop_index("ix_candidates_station_id", table_name="candidates")
    op.drop_index("ix_candidates_org_id", table_name="candidates")
    op.drop_table("candidates")

    op.drop_index("ix_stations_city", table_name="stations")
    op.drop_index("ix_stations_org_id", table_name="stations")
    op.drop_table("stations")
