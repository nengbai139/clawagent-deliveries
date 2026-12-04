"""压测专用 schema 的表规格（8 张业务表）。

⚠️ **这份规格是「生成器」与「测试」共同的真源**，但**不是**建表的真源 ——
建表的真源是 Alembic 迁移 `migrations/perf/versions/0001_perf_schema.py`。
两者由 `test_perf_seed.py::test_migrated_schema_matches_spec` 比对 ⇒ 漂移会被测出来。

设计口径（对齐客户统一技术约定）：

- 每张表都有公共列 `id(UUID) / org_id / site_id / created_at / created_by /
  updated_at / deleted_at`（软删除 ⇒ `deleted_at` 可空、初始全为 NULL）；
- 金额一律以**「分」存整数**（`amount_cents` / `unit_price_cents`，BIGINT）；
- 表只建在压测专用 schema `perf` 里 ⇒ 生成器只碰这个 schema。
"""

from __future__ import annotations

from dataclasses import dataclass, field

PERF_SCHEMA = "perf"

#: 公共列（顺序固定 ⇒ INSERT 的列序稳定 ⇒ 哈希可复现）
COMMON_COLUMNS: tuple[str, ...] = (
    "id",
    "org_id",
    "site_id",
    "created_at",
    "created_by",
    "updated_at",
    "deleted_at",
)


@dataclass(frozen=True)
class ColumnSpec:
    """一列的规格。"""

    name: str
    #: uuid | string | text | int | bigint | bool | timestamp | vector
    type: str
    nullable: bool = False
    length: int | None = None

    def ddl_type(self, *, dialect: str) -> str:
        """DDL 类型（PostgreSQL 与 SQLite 都能建）。"""
        if self.type == "uuid":
            return "UUID" if dialect == "postgresql" else "CHAR(32)"
        if self.type == "string":
            return f"VARCHAR({self.length or 64})"
        if self.type == "text":
            return "TEXT"
        if self.type == "int":
            return "INTEGER"
        if self.type == "bigint":
            return "BIGINT"
        if self.type == "bool":
            return "BOOLEAN"
        if self.type == "timestamp":
            return "TIMESTAMP WITH TIME ZONE" if dialect == "postgresql" else "TIMESTAMP"
        if self.type == "vector":
            # pgvector：扩展可用时用真向量列；否则退化成 TEXT（保证没装扩展也能跑）
            return "VECTOR(768)" if dialect == "postgresql" else "TEXT"
        raise ValueError(f"未知列类型：{self.type}")


@dataclass(frozen=True)
class IndexSpec:
    name: str
    columns: tuple[str, ...]
    unique: bool = False


@dataclass(frozen=True)
class ForeignKeySpec:
    name: str
    columns: tuple[str, ...]
    referred_table: str
    referred_columns: tuple[str, ...] = ("id",)


@dataclass(frozen=True)
class TableSpec:
    name: str
    columns: tuple[ColumnSpec, ...]
    indexes: tuple[IndexSpec, ...] = field(default_factory=tuple)
    foreign_keys: tuple[ForeignKeySpec, ...] = field(default_factory=tuple)

    @property
    def column_names(self) -> tuple[str, ...]:
        return tuple(c.name for c in self.columns)

    def column(self, name: str) -> ColumnSpec:
        for c in self.columns:
            if c.name == name:
                return c
        raise KeyError(f"表 {self.name} 没有列 {name}")


def _cols(*items: tuple[str, str, bool, int | None]) -> tuple[ColumnSpec, ...]:
    return tuple(ColumnSpec(name=n, type=t, nullable=null, length=ln) for n, t, null, ln in items)


#: 8 张压测业务表
TABLE_SPECS: tuple[TableSpec, ...] = (
    TableSpec(
        name="organizations",
        columns=_cols(
            ("id", "uuid", False, None),
            ("org_id", "uuid", False, None),
            ("site_id", "uuid", False, None),
            ("name", "string", False, 160),
            ("unified_social_credit_code", "string", False, 32),
            ("industry", "string", False, 32),
            ("member_level", "string", False, 16),
            ("employee_scale", "int", False, None),
            ("status", "string", False, 16),
            ("created_at", "timestamp", False, None),
            ("created_by", "string", True, 64),
            ("updated_at", "timestamp", False, None),
            ("deleted_at", "timestamp", True, None),
        ),
        indexes=(
            IndexSpec("uq_organizations_credit_code", ("unified_social_credit_code",), True),
            IndexSpec("ix_organizations_org_id", ("org_id",)),
            IndexSpec("ix_organizations_site_id", ("site_id",)),
            IndexSpec("ix_organizations_status", ("status",)),
            IndexSpec("ix_organizations_industry", ("industry",)),
            IndexSpec("ix_organizations_member_level", ("member_level",)),
        ),
    ),
    TableSpec(
        name="contacts",
        columns=_cols(
            ("id", "uuid", False, None),
            ("org_id", "uuid", False, None),
            ("site_id", "uuid", False, None),
            ("enterprise_id", "uuid", False, None),
            ("name", "string", False, 64),
            ("title", "string", True, 64),
            ("email", "string", False, 128),
            ("mobile", "string", False, 32),
            ("id_card", "string", False, 32),
            ("address", "string", True, 255),
            ("is_primary", "bool", False, None),
            ("status", "string", False, 16),
            ("created_at", "timestamp", False, None),
            ("created_by", "string", True, 64),
            ("updated_at", "timestamp", False, None),
            ("deleted_at", "timestamp", True, None),
        ),
        indexes=(
            IndexSpec("ix_contacts_org_id", ("org_id",)),
            IndexSpec("ix_contacts_site_id", ("site_id",)),
            IndexSpec("ix_contacts_enterprise_id", ("enterprise_id",)),
            IndexSpec("ix_contacts_status", ("status",)),
            IndexSpec("ix_contacts_email", ("email",)),
        ),
        foreign_keys=(
            ForeignKeySpec("fk_contacts_enterprise_id", ("enterprise_id",), "organizations"),
        ),
    ),
    TableSpec(
        name="interactions",
        columns=_cols(
            ("id", "uuid", False, None),
            ("org_id", "uuid", False, None),
            ("site_id", "uuid", False, None),
            ("enterprise_id", "uuid", False, None),
            ("contact_id", "uuid", True, None),
            ("channel", "string", False, 16),
            ("interaction_type", "string", False, 32),
            ("status", "string", False, 16),
            ("happened_at", "timestamp", False, None),
            ("amount_cents", "bigint", True, None),
            ("note", "text", True, None),
            ("created_at", "timestamp", False, None),
            ("created_by", "string", True, 64),
            ("updated_at", "timestamp", False, None),
            ("deleted_at", "timestamp", True, None),
        ),
        indexes=(
            IndexSpec("ix_interactions_org_id", ("org_id",)),
            IndexSpec("ix_interactions_enterprise_id", ("enterprise_id",)),
            IndexSpec("ix_interactions_contact_id", ("contact_id",)),
            IndexSpec("ix_interactions_happened_at", ("happened_at",)),
            IndexSpec("ix_interactions_status", ("status",)),
            IndexSpec("ix_interactions_type", ("interaction_type",)),
        ),
        foreign_keys=(
            ForeignKeySpec("fk_interactions_enterprise_id", ("enterprise_id",), "organizations"),
            ForeignKeySpec("fk_interactions_contact_id", ("contact_id",), "contacts"),
        ),
    ),
    TableSpec(
        name="demand_supply_items",
        columns=_cols(
            ("id", "uuid", False, None),
            ("org_id", "uuid", False, None),
            ("site_id", "uuid", False, None),
            ("enterprise_id", "uuid", False, None),
            ("item_type", "string", False, 16),
            ("category", "string", False, 32),
            ("title", "string", False, 255),
            ("quantity", "int", False, None),
            ("unit_price_cents", "bigint", True, None),
            ("currency", "string", False, 8),
            ("status", "string", False, 16),
            ("published_at", "timestamp", False, None),
            ("created_at", "timestamp", False, None),
            ("created_by", "string", True, 64),
            ("updated_at", "timestamp", False, None),
            ("deleted_at", "timestamp", True, None),
        ),
        indexes=(
            IndexSpec("ix_demand_supply_items_org_id", ("org_id",)),
            IndexSpec("ix_demand_supply_items_enterprise_id", ("enterprise_id",)),
            IndexSpec("ix_demand_supply_items_status", ("status",)),
            IndexSpec("ix_demand_supply_items_type", ("item_type",)),
            IndexSpec("ix_demand_supply_items_published_at", ("published_at",)),
        ),
        foreign_keys=(
            ForeignKeySpec(
                "fk_demand_supply_items_enterprise_id", ("enterprise_id",), "organizations"
            ),
        ),
    ),
    TableSpec(
        name="knowledge_documents",
        columns=_cols(
            ("id", "uuid", False, None),
            ("org_id", "uuid", False, None),
            ("site_id", "uuid", False, None),
            ("enterprise_id", "uuid", True, None),
            ("title", "string", False, 255),
            ("category", "string", False, 32),
            ("doc_type", "string", False, 16),
            ("version", "int", False, None),
            ("word_count", "int", False, None),
            ("status", "string", False, 16),
            ("published_at", "timestamp", False, None),
            ("created_at", "timestamp", False, None),
            ("created_by", "string", True, 64),
            ("updated_at", "timestamp", False, None),
            ("deleted_at", "timestamp", True, None),
        ),
        indexes=(
            IndexSpec("ix_knowledge_documents_org_id", ("org_id",)),
            IndexSpec("ix_knowledge_documents_enterprise_id", ("enterprise_id",)),
            IndexSpec("ix_knowledge_documents_status", ("status",)),
            IndexSpec("ix_knowledge_documents_category", ("category",)),
        ),
        foreign_keys=(
            ForeignKeySpec(
                "fk_knowledge_documents_enterprise_id", ("enterprise_id",), "organizations"
            ),
        ),
    ),
    TableSpec(
        name="document_chunks",
        columns=_cols(
            ("id", "uuid", False, None),
            ("org_id", "uuid", False, None),
            ("site_id", "uuid", False, None),
            ("document_id", "uuid", False, None),
            ("chunk_index", "int", False, None),
            ("content", "text", False, None),
            ("token_count", "int", False, None),
            ("embedding", "vector", True, None),
            ("created_at", "timestamp", False, None),
            ("created_by", "string", True, 64),
            ("updated_at", "timestamp", False, None),
            ("deleted_at", "timestamp", True, None),
        ),
        indexes=(
            IndexSpec("ix_document_chunks_org_id", ("org_id",)),
            IndexSpec("ix_document_chunks_document_id", ("document_id",)),
            IndexSpec("uq_document_chunks_document_index", ("document_id", "chunk_index"), True),
        ),
        foreign_keys=(
            ForeignKeySpec("fk_document_chunks_document_id", ("document_id",), "knowledge_documents"),
        ),
    ),
    TableSpec(
        name="events",
        columns=_cols(
            ("id", "uuid", False, None),
            ("org_id", "uuid", False, None),
            ("site_id", "uuid", False, None),
            ("enterprise_id", "uuid", True, None),
            ("name", "string", False, 255),
            ("event_type", "string", False, 32),
            ("venue", "string", False, 160),
            ("capacity", "int", False, None),
            ("registration_count", "int", False, None),
            ("status", "string", False, 16),
            ("starts_at", "timestamp", False, None),
            ("ends_at", "timestamp", False, None),
            ("created_at", "timestamp", False, None),
            ("created_by", "string", True, 64),
            ("updated_at", "timestamp", False, None),
            ("deleted_at", "timestamp", True, None),
        ),
        indexes=(
            IndexSpec("ix_events_org_id", ("org_id",)),
            IndexSpec("ix_events_site_id", ("site_id",)),
            IndexSpec("ix_events_status", ("status",)),
            IndexSpec("ix_events_starts_at", ("starts_at",)),
        ),
        foreign_keys=(
            ForeignKeySpec("fk_events_enterprise_id", ("enterprise_id",), "organizations"),
        ),
    ),
    TableSpec(
        name="event_registrations",
        columns=_cols(
            ("id", "uuid", False, None),
            ("org_id", "uuid", False, None),
            ("site_id", "uuid", False, None),
            ("event_id", "uuid", False, None),
            ("contact_id", "uuid", True, None),
            ("registration_status", "string", False, 16),
            ("registered_at", "timestamp", False, None),
            ("checkin_at", "timestamp", True, None),
            ("source", "string", False, 32),
            ("created_at", "timestamp", False, None),
            ("created_by", "string", True, 64),
            ("updated_at", "timestamp", False, None),
            ("deleted_at", "timestamp", True, None),
        ),
        indexes=(
            IndexSpec("ix_event_registrations_org_id", ("org_id",)),
            IndexSpec("ix_event_registrations_event_id", ("event_id",)),
            IndexSpec("ix_event_registrations_contact_id", ("contact_id",)),
            IndexSpec("ix_event_registrations_status", ("registration_status",)),
            IndexSpec("ix_event_registrations_registered_at", ("registered_at",)),
        ),
        foreign_keys=(
            ForeignKeySpec("fk_event_registrations_event_id", ("event_id",), "events"),
            ForeignKeySpec("fk_event_registrations_contact_id", ("contact_id",), "contacts"),
        ),
    ),
)

TABLE_SPEC_BY_NAME = {t.name: t for t in TABLE_SPECS}
TABLE_NAMES: tuple[str, ...] = tuple(t.name for t in TABLE_SPECS)
