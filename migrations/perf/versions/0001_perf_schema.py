"""压测专用 schema（perf）与 8 张业务表（订单 2961 · S4-PERF-001）

Revision ID: 0001_perf_schema
Revises: (基线)
Create Date: 2026-11-30

⚠️ **为什么是独立的 Alembic 链**（而不是接在应用链后面）：

- 压测表**不是应用业务表** ⇒ 不进 `app/core/db.py` 的 `Base.metadata`
  ⇒ ⇒ 应用的 `create_all` / `require_migrated` 不会碰到它们 ⇒
  ⇒ **压测 schema 与应用 schema 彻底隔离**；
- 应用迁移链的版本表在 `public` schema ⇒ 压测链的版本表在 `perf` schema
  ⇒ ⇒ 两套链的 revision 互不干扰（`alembic -c alembic_perf.ini upgrade head`）。

⚠️ **公共列口径**（对齐客户统一技术约定）：每张表都有
`id(UUID) / org_id / site_id / created_at / created_by / updated_at / deleted_at`，
`deleted_at` 可空（软删除，初始全为 NULL）；金额一律以**「分」存整数**。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_perf_schema"
down_revision = None
branch_labels = None
depends_on = None

#: 压测专用 schema（**只允许**生成器在这个 schema 里操作）
SCHEMA = "perf"

#: 只读统计视图（`SELECT * FROM perf.v_counts` ⇒ 八行 object|count）
VIEW_NAME = "v_counts"

#: 八张压测业务表（**写死在这里**，不 import 应用代码 ⇒ ⇒ 迁移一旦发布就冻结）
#: ⚠️ **为什么不从 `app.perf.schema` import**：迁移是**历史事实** ⇒ 引用会变的
#:     应用代码 ⇒ 将来改了表清单 ⇒ 老迁移的行为跟着变 ⇒ ⇒ 基线不可复现。
PERF_TABLES: tuple[str, ...] = (
    "organizations",
    "contacts",
    "interactions",
    "demand_supply_items",
    "knowledge_documents",
    "document_chunks",
    "events",
    "event_registrations",
)


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def _schema_arg():
    """PostgreSQL ⇒ 带 schema；SQLite（本地兜底）⇒ 不带（SQLite 没有 schema）。"""
    return SCHEMA if _is_postgres() else None


class _VectorType(sa.types.UserDefinedType):
    """pgvector 的向量列（`VECTOR(768)`）。"""

    cache_ok = True

    def get_col_spec(self, **kw) -> str:
        return "VECTOR(768)"


def _VECTOR_TYPE():
    """pgvector 的 `VECTOR(768)`；扩展不可用时退化成 TEXT（保证没装扩展也能建表）。

    ⚠️ **为什么留后路**：压测环境可能没装 pgvector ⇒ ⇒ 建表不能因此失败
    ⇒ ⇒ 退化到 TEXT（列还在 ⇒ 生成/统计/哈希都不受影响）。
    """
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return sa.Text()
    available = bind.execute(
        sa.text("SELECT 1 FROM pg_available_extensions WHERE name = 'vector'")
    ).scalar()
    if not available:
        return sa.Text()
    try:
        bind.execute(sa.text("CREATE EXTENSION IF NOT EXISTS vector"))
    except Exception:  # pragma: no cover - 没有建扩展的权限
        return sa.Text()
    return _VectorType()


def upgrade() -> None:
    if _is_postgres():
        op.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")

    op.create_table(
        "organizations",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("unified_social_credit_code", sa.String(length=32), nullable=False),
        sa.Column("industry", sa.String(length=32), nullable=False),
        sa.Column("member_level", sa.String(length=16), nullable=False),
        sa.Column("employee_scale", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        schema=_schema_arg(),
    )

    op.create_index(
        "uq_organizations_credit_code",
        "organizations",
        ['unified_social_credit_code'],
        unique=True,
        schema=_schema_arg(),
    )
    op.create_index(
        "ix_organizations_org_id",
        "organizations",
        ['org_id'],
        unique=False,
        schema=_schema_arg(),
    )
    op.create_index(
        "ix_organizations_site_id",
        "organizations",
        ['site_id'],
        unique=False,
        schema=_schema_arg(),
    )
    op.create_index(
        "ix_organizations_status",
        "organizations",
        ['status'],
        unique=False,
        schema=_schema_arg(),
    )
    op.create_index(
        "ix_organizations_industry",
        "organizations",
        ['industry'],
        unique=False,
        schema=_schema_arg(),
    )
    op.create_index(
        "ix_organizations_member_level",
        "organizations",
        ['member_level'],
        unique=False,
        schema=_schema_arg(),
    )


    op.create_table(
        "contacts",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("enterprise_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=64), nullable=True),
        sa.Column("email", sa.String(length=128), nullable=False),
        sa.Column("mobile", sa.String(length=32), nullable=False),
        sa.Column("id_card", sa.String(length=32), nullable=False),
        sa.Column("address", sa.String(length=255), nullable=True),
        sa.Column("is_primary", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        schema=_schema_arg(),
    )

    op.create_index(
        "ix_contacts_org_id",
        "contacts",
        ['org_id'],
        unique=False,
        schema=_schema_arg(),
    )
    op.create_index(
        "ix_contacts_site_id",
        "contacts",
        ['site_id'],
        unique=False,
        schema=_schema_arg(),
    )
    op.create_index(
        "ix_contacts_enterprise_id",
        "contacts",
        ['enterprise_id'],
        unique=False,
        schema=_schema_arg(),
    )
    op.create_index(
        "ix_contacts_status",
        "contacts",
        ['status'],
        unique=False,
        schema=_schema_arg(),
    )
    op.create_index(
        "ix_contacts_email",
        "contacts",
        ['email'],
        unique=False,
        schema=_schema_arg(),
    )

    op.create_foreign_key(
        "fk_contacts_enterprise_id",
        "contacts",
        "organizations",
        ['enterprise_id'],
        ['id'],
        source_schema=_schema_arg(),
        referent_schema=_schema_arg(),
    )

    op.create_table(
        "interactions",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("enterprise_id", sa.Uuid(), nullable=False),
        sa.Column("contact_id", sa.Uuid(), nullable=True),
        sa.Column("channel", sa.String(length=16), nullable=False),
        sa.Column("interaction_type", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("happened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("amount_cents", sa.BigInteger(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        schema=_schema_arg(),
    )

    op.create_index(
        "ix_interactions_org_id",
        "interactions",
        ['org_id'],
        unique=False,
        schema=_schema_arg(),
    )
    op.create_index(
        "ix_interactions_enterprise_id",
        "interactions",
        ['enterprise_id'],
        unique=False,
        schema=_schema_arg(),
    )
    op.create_index(
        "ix_interactions_contact_id",
        "interactions",
        ['contact_id'],
        unique=False,
        schema=_schema_arg(),
    )
    op.create_index(
        "ix_interactions_happened_at",
        "interactions",
        ['happened_at'],
        unique=False,
        schema=_schema_arg(),
    )
    op.create_index(
        "ix_interactions_status",
        "interactions",
        ['status'],
        unique=False,
        schema=_schema_arg(),
    )
    op.create_index(
        "ix_interactions_type",
        "interactions",
        ['interaction_type'],
        unique=False,
        schema=_schema_arg(),
    )

    op.create_foreign_key(
        "fk_interactions_enterprise_id",
        "interactions",
        "organizations",
        ['enterprise_id'],
        ['id'],
        source_schema=_schema_arg(),
        referent_schema=_schema_arg(),
    )
    op.create_foreign_key(
        "fk_interactions_contact_id",
        "interactions",
        "contacts",
        ['contact_id'],
        ['id'],
        source_schema=_schema_arg(),
        referent_schema=_schema_arg(),
    )

    op.create_table(
        "demand_supply_items",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("enterprise_id", sa.Uuid(), nullable=False),
        sa.Column("item_type", sa.String(length=16), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price_cents", sa.BigInteger(), nullable=True),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        schema=_schema_arg(),
    )

    op.create_index(
        "ix_demand_supply_items_org_id",
        "demand_supply_items",
        ['org_id'],
        unique=False,
        schema=_schema_arg(),
    )
    op.create_index(
        "ix_demand_supply_items_enterprise_id",
        "demand_supply_items",
        ['enterprise_id'],
        unique=False,
        schema=_schema_arg(),
    )
    op.create_index(
        "ix_demand_supply_items_status",
        "demand_supply_items",
        ['status'],
        unique=False,
        schema=_schema_arg(),
    )
    op.create_index(
        "ix_demand_supply_items_type",
        "demand_supply_items",
        ['item_type'],
        unique=False,
        schema=_schema_arg(),
    )
    op.create_index(
        "ix_demand_supply_items_published_at",
        "demand_supply_items",
        ['published_at'],
        unique=False,
        schema=_schema_arg(),
    )

    op.create_foreign_key(
        "fk_demand_supply_items_enterprise_id",
        "demand_supply_items",
        "organizations",
        ['enterprise_id'],
        ['id'],
        source_schema=_schema_arg(),
        referent_schema=_schema_arg(),
    )

    op.create_table(
        "knowledge_documents",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("enterprise_id", sa.Uuid(), nullable=True),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("doc_type", sa.String(length=16), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("word_count", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        schema=_schema_arg(),
    )

    op.create_index(
        "ix_knowledge_documents_org_id",
        "knowledge_documents",
        ['org_id'],
        unique=False,
        schema=_schema_arg(),
    )
    op.create_index(
        "ix_knowledge_documents_enterprise_id",
        "knowledge_documents",
        ['enterprise_id'],
        unique=False,
        schema=_schema_arg(),
    )
    op.create_index(
        "ix_knowledge_documents_status",
        "knowledge_documents",
        ['status'],
        unique=False,
        schema=_schema_arg(),
    )
    op.create_index(
        "ix_knowledge_documents_category",
        "knowledge_documents",
        ['category'],
        unique=False,
        schema=_schema_arg(),
    )

    op.create_foreign_key(
        "fk_knowledge_documents_enterprise_id",
        "knowledge_documents",
        "organizations",
        ['enterprise_id'],
        ['id'],
        source_schema=_schema_arg(),
        referent_schema=_schema_arg(),
    )

    op.create_table(
        "document_chunks",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=False),
        sa.Column("embedding", _VECTOR_TYPE(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        schema=_schema_arg(),
    )

    op.create_index(
        "ix_document_chunks_org_id",
        "document_chunks",
        ['org_id'],
        unique=False,
        schema=_schema_arg(),
    )
    op.create_index(
        "ix_document_chunks_document_id",
        "document_chunks",
        ['document_id'],
        unique=False,
        schema=_schema_arg(),
    )
    op.create_index(
        "uq_document_chunks_document_index",
        "document_chunks",
        ['document_id', 'chunk_index'],
        unique=True,
        schema=_schema_arg(),
    )

    op.create_foreign_key(
        "fk_document_chunks_document_id",
        "document_chunks",
        "knowledge_documents",
        ['document_id'],
        ['id'],
        source_schema=_schema_arg(),
        referent_schema=_schema_arg(),
    )

    op.create_table(
        "events",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("enterprise_id", sa.Uuid(), nullable=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("venue", sa.String(length=160), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=False),
        sa.Column("registration_count", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        schema=_schema_arg(),
    )

    op.create_index(
        "ix_events_org_id",
        "events",
        ['org_id'],
        unique=False,
        schema=_schema_arg(),
    )
    op.create_index(
        "ix_events_site_id",
        "events",
        ['site_id'],
        unique=False,
        schema=_schema_arg(),
    )
    op.create_index(
        "ix_events_status",
        "events",
        ['status'],
        unique=False,
        schema=_schema_arg(),
    )
    op.create_index(
        "ix_events_starts_at",
        "events",
        ['starts_at'],
        unique=False,
        schema=_schema_arg(),
    )

    op.create_foreign_key(
        "fk_events_enterprise_id",
        "events",
        "organizations",
        ['enterprise_id'],
        ['id'],
        source_schema=_schema_arg(),
        referent_schema=_schema_arg(),
    )

    op.create_table(
        "event_registrations",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("contact_id", sa.Uuid(), nullable=True),
        sa.Column("registration_status", sa.String(length=16), nullable=False),
        sa.Column("registered_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("checkin_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        schema=_schema_arg(),
    )

    op.create_index(
        "ix_event_registrations_org_id",
        "event_registrations",
        ['org_id'],
        unique=False,
        schema=_schema_arg(),
    )
    op.create_index(
        "ix_event_registrations_event_id",
        "event_registrations",
        ['event_id'],
        unique=False,
        schema=_schema_arg(),
    )
    op.create_index(
        "ix_event_registrations_contact_id",
        "event_registrations",
        ['contact_id'],
        unique=False,
        schema=_schema_arg(),
    )
    op.create_index(
        "ix_event_registrations_status",
        "event_registrations",
        ['registration_status'],
        unique=False,
        schema=_schema_arg(),
    )
    op.create_index(
        "ix_event_registrations_registered_at",
        "event_registrations",
        ['registered_at'],
        unique=False,
        schema=_schema_arg(),
    )

    op.create_foreign_key(
        "fk_event_registrations_event_id",
        "event_registrations",
        "events",
        ['event_id'],
        ['id'],
        source_schema=_schema_arg(),
        referent_schema=_schema_arg(),
    )
    op.create_foreign_key(
        "fk_event_registrations_contact_id",
        "event_registrations",
        "contacts",
        ['contact_id'],
        ['id'],
        source_schema=_schema_arg(),
        referent_schema=_schema_arg(),
    )

    # ── 只读统计视图：SELECT * FROM perf.v_counts ⇒ 八行 object|count ──
    prefix = f"{SCHEMA}." if _is_postgres() else ""
    cast = "::bigint" if _is_postgres() else ""
    _view_sql = " UNION ALL ".join(
        f"SELECT '{name}' AS object, count(*){cast} AS count FROM {prefix}{name}"
        for name in PERF_TABLES
    )
    if _is_postgres():
        op.execute(f"CREATE VIEW {SCHEMA}.{VIEW_NAME} AS " + _view_sql)
    else:
        op.execute(f"CREATE VIEW {VIEW_NAME} AS " + _view_sql)



def downgrade() -> None:
    if _is_postgres():
        op.execute(f"DROP VIEW IF EXISTS {SCHEMA}.{VIEW_NAME}")
    else:
        op.execute(f"DROP VIEW IF EXISTS {VIEW_NAME}")

    op.drop_table("event_registrations", schema=_schema_arg())
    op.drop_table("events", schema=_schema_arg())
    op.drop_table("document_chunks", schema=_schema_arg())
    op.drop_table("knowledge_documents", schema=_schema_arg())
    op.drop_table("demand_supply_items", schema=_schema_arg())
    op.drop_table("interactions", schema=_schema_arg())
    op.drop_table("contacts", schema=_schema_arg())
    op.drop_table("organizations", schema=_schema_arg())

    if _is_postgres():
        op.execute(f"DROP SCHEMA IF EXISTS {SCHEMA}")
