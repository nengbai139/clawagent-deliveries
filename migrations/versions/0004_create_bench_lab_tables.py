"""创建压测实验台表（订单 #2982 · 数据库连接池与参数调优）

Revision ID: 0004_bench_lab_tables
Revises: 0003_audit_logs
Create Date: 2026-12-02

⚠️ **只建实验表**：`lab_tenants` / `lab_records` 是压测用的虚构数据表
（`lab_` 前缀，与业务表物理隔离）；字段沿用客户统一技术约定
（id/org_id/site_id/created_at/created_by/updated_at/deleted_at，
金额以「分」存整数）。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0004_bench_lab_tables"
down_revision = "0003_audit_logs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "lab_tenants",
        sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("site_id", sa.String(length=36), nullable=True),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_lab_tenants_org_id", "lab_tenants", ["org_id"])

    op.create_table(
        "lab_records",
        sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("site_id", sa.String(length=36), nullable=True),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.String(length=128), nullable=False),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_lab_records_org_id", "lab_records", ["org_id"])
    op.create_index("ix_lab_records_tenant_id", "lab_records", ["tenant_id"])
    op.create_index("ix_lab_records_status", "lab_records", ["status"])


def downgrade() -> None:
    op.drop_index("ix_lab_records_status", table_name="lab_records")
    op.drop_index("ix_lab_records_tenant_id", table_name="lab_records")
    op.drop_index("ix_lab_records_org_id", table_name="lab_records")
    op.drop_table("lab_records")
    op.drop_index("ix_lab_tenants_org_id", table_name="lab_tenants")
    op.drop_table("lab_tenants")
