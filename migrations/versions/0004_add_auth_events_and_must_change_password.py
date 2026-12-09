"""新增 auth_events 认证事件表 + employees.must_change_password（订单 #2949）

Revision ID: 0004_auth_events
Revises: 0003_audit_logs
Create Date: 2026-12-09

- auth_events：每次登录尝试都记一条，九个白名单字段，不存密码。
- employees.must_change_password：口令登录成功后被要求先改密的标志位。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0004_auth_events"
down_revision = "0003_audit_logs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # SQLite 的 ALTER TABLE ADD COLUMN NOT NULL 需要默认值；PG 上无害
    op.add_column(
        "employees",
        sa.Column(
            "must_change_password",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.create_table(
        "auth_events",
        sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=True),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("result", sa.String(length=16), nullable=False),
        sa.Column("reason_code", sa.String(length=64), nullable=True),
        sa.Column("ip", sa.String(length=64), nullable=True),
        sa.Column("user_agent", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_auth_events_org_id", "auth_events", ["org_id"])
    op.create_index("ix_auth_events_user_id", "auth_events", ["user_id"])
    op.create_index("ix_auth_events_event_type", "auth_events", ["event_type"])
    op.create_index("ix_auth_events_result", "auth_events", ["result"])


def downgrade() -> None:
    op.drop_index("ix_auth_events_result", table_name="auth_events")
    op.drop_index("ix_auth_events_event_type", table_name="auth_events")
    op.drop_index("ix_auth_events_user_id", table_name="auth_events")
    op.drop_index("ix_auth_events_org_id", table_name="auth_events")
    op.drop_table("auth_events")
    op.drop_column("employees", "must_change_password")
