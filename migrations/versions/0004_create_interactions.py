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
    #
    # ⚠️ **无权限时优雅降级，绝不阻断部署**（2026-12-09 改进）：
    #   `CREATE EXTENSION` 需要数据库 owner（pg_trgm 自 PG13 起是 trusted
    #   extension，**不需要 superuser**，但要求当前用户是该库 owner 且有
    #   CREATE 权限）。若部署用的账号不是 owner / 扩展未安装 ⇒ 不能直接
    #   让整个迁移失败（那会把库停在半建状态）。⇒ 用 **SAVEPOINT** 包住：
    #   失败只回滚这一段，**表结构与普通索引照常建出**，仅少了 GIN 索引
    #   （`q` 的 ILIKE 仍正确工作，只是走顺序扫描、慢一些）⇒ 由 DBA 事后
    #   `CREATE EXTENSION pg_trgm` + 重建索引即可恢复性能。
    if op.get_bind().dialect.name == "postgresql":
        _try_create_trgm_index(op)


def _try_create_trgm_index(op) -> None:
    """尽力建 pg_trgm 扩展与 GIN 索引；无权限则降级并留日志。"""
    import logging

    from sqlalchemy.exc import DBAPIError, OperationalError, ProgrammingError

    log = logging.getLogger("alembic.runtime.migration")
    conn = op.get_bind()
    savepoint = conn.begin_nested()
    try:
        op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
        op.execute(
            "CREATE INDEX ix_interactions_summary_trgm "
            "ON interactions USING GIN (summary gin_trgm_ops)"
        )
        savepoint.commit()
    except (ProgrammingError, OperationalError, DBAPIError) as exc:
        savepoint.rollback()
        log.warning(
            "[0004] 跳过 pg_trgm GIN 索引（当前账号无 CREATE EXTENSION 权限"
            "或扩展未安装）：%s\n"
            "   ⇒ 表与普通索引已正常建出，`q` 的 ILIKE 仍可用（走顺序扫描）。\n"
            "   ⇒ 恢复性能：DBA 执行 `CREATE EXTENSION pg_trgm` 后，"
            "再手工建 `ix_interactions_summary_trgm`。",
            exc,
        )


def downgrade() -> None:
    # ⚠️ **索引可能本就没建**（upgrade 时降级过）⇒ `IF EXISTS` 已覆盖。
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
