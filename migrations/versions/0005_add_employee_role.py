"""employees 表加 role 列（IAM 角色替身，订单 2935）

Revision ID: 0005_employee_role
Revises: 0004_crm_core_objects
Create Date: 2026-12-08

⚠️ **为什么加这一列**：S2-IAM（身份、角色与数据范围）工单还没合入 ⇒ ⇒
   企业 360 概览需要一个「角色 → 可见对象 / 可见金额」的来源 ⇒ ⇒ 借 employees
   表加一列**占位**（app/crm/scopes.py 读它）⇒ ⇒ S2-IAM 合入后由它接管，
   这一列可以按下面的 downgrade 回滚。

回滚：`alembic downgrade 0004_crm_core_objects` ⇒ 角色信息丢失
（**先确认 S2-IAM 已接管**再回滚）。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0005_employee_role"
down_revision = "0004_crm_core_objects"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "employees",
        sa.Column(
            "role",
            sa.String(length=16),
            nullable=False,
            server_default="viewer",
        ),
    )


def downgrade() -> None:
    op.drop_column("employees", "role")
