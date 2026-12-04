"""压测数据的统计与规范化哈希。

口径（投标方案 §3「口径」段）：

- 数量**只认** `COUNT(*)`（不看生成器自己数了多少 ⇒ 漏写/重复都能查出来）；
- 同时输出有效数（`deleted_at IS NULL` ⇒ 初始状态 `active = total`）；
- 孤儿数（外键悬挂的行数）必须为 0；
- **规范化哈希**：去掉耗时/时间戳等运行字段 ⇒ 按 UTF-8、键排序逐字节比较 ⇒
  两次重置的统计必须完全一致；
- 表级哈希从**库里读回来**算（⇒ 证明库里真的躺着这些数据）。
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from app.perf.pii import PiiHit
from app.perf.schema import TABLE_SPECS, TableSpec
from app.perf.writer import BulkWriter

#: **运行字段**（每次跑都会变 ⇒ 比较基线时必须剔除）
RUNTIME_FIELDS: frozenset[str] = frozenset({"generated_at", "elapsed_seconds"})

#: DB 侧的「替身文法」抽查（证明**库里**的值也是虚构替身，不只是生成器里是）
#: 表名 ⇒ [(列名, 违规条件 SQL 片段), ...]
SUBSTITUTE_CHECKS: dict[str, tuple[tuple[str, list[str]], ...]] = {
    "organizations": (("name", ["%（虚构）%"]),),
    "contacts": (
        ("email", ["%@example.test"]),
        ("mobile", ["+86-000-TEST-%"]),
        ("id_card", ["TESTID-%"]),
        ("name", ["虚构人%"]),
        ("address", ["%示例%", "%测试%", "%占位%"]),
    ),
    "interactions": (("note", ["%【虚构】%"]),),
    "demand_supply_items": (("title", ["%【虚构】%"]),),
    "knowledge_documents": (("title", ["%【虚构】%"]),),
    "document_chunks": (("content", ["%【虚构】%"]),),
    "events": (("name", ["%【虚构】%"]),),
    "event_registrations": (),
}


def canonical_stats(stats: dict[str, Any]) -> str:
    """统计快照的**规范化**形式（剔除运行字段 + 键排序 + 紧凑分隔符）。"""
    clean = {k: v for k, v in stats.items() if k not in RUNTIME_FIELDS}
    return json.dumps(clean, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def canonical_sha256(stats: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_stats(stats).encode("utf-8")).hexdigest()


@dataclass
class TableStat:
    """一张表的统计。"""

    object: str
    expected_count: int
    total_count: int
    active_count: int
    orphan_count: int
    pii_hit_count: int
    table_sha256: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "object": self.object,
            "expected_count": self.expected_count,
            "total_count": self.total_count,
            "active_count": self.active_count,
            "orphan_count": self.orphan_count,
            "pii_hit_count": self.pii_hit_count,
            "table_sha256": self.table_sha256,
        }


def _orphan_count(writer: BulkWriter, spec: TableSpec) -> int:
    """外键悬挂的行数（正常情况必须为 0）。"""
    total = 0
    for fk in spec.foreign_keys:
        col = fk.columns[0]
        ref = fk.referred_table
        ref_col = fk.referred_columns[0]
        sql = (
            f"SELECT count(*) FROM {writer.qualified(spec.name)} t "
            f"LEFT JOIN {writer.qualified(ref)} r ON t.{col} = r.{ref_col} "
            f"WHERE t.{col} IS NOT NULL AND r.{ref_col} IS NULL"
        )
        total += int(writer.connection.exec_driver_sql(sql).scalar())
    return total


def collect_stats(
    writer: BulkWriter,
    *,
    expected_counts: dict[str, int],
    pii_hits: list[PiiHit] | None = None,
    seed: int | None = None,
    profile_sha256: str | None = None,
    schema_revision: str | None = None,
    generated_at: str | None = None,
    elapsed_seconds: float | None = None,
    environment: str = "perf",
) -> dict[str, Any]:
    """采集八张表的统计 ⇒ 统计快照（`perf_stats.json` 的内容）。"""
    pii_hits = pii_hits or []
    hits_by_table: dict[str, int] = {}
    for hit in pii_hits:
        hits_by_table[hit.table] = hits_by_table.get(hit.table, 0) + 1

    columns: list[dict[str, Any]] = []
    checks: list[dict[str, Any]] = []
    for spec in TABLE_SPECS:
        total = writer.count(spec.name)
        active = writer.count_where(spec.name, "deleted_at IS NULL")
        orphans = _orphan_count(writer, spec)
        table_hash = writer.table_hash(spec)

        # DB 侧的替身文法抽查（命中即视为个人信息命中）
        db_hits = 0
        for column, patterns in SUBSTITUTE_CHECKS.get(spec.name, ()):
            db_hits += writer.count_not_like(spec.name, column, patterns)

        pii_count = hits_by_table.get(spec.name, 0) + db_hits
        stat = TableStat(
            object=spec.name,
            expected_count=int(expected_counts.get(spec.name, 0)),
            total_count=total,
            active_count=active,
            orphan_count=orphans,
            pii_hit_count=pii_count,
            table_sha256=table_hash,
        )
        columns.append(stat.as_dict())

        checks.append(
            {
                "object": spec.name,
                "check": "count_equals_expected",
                "expected": stat.expected_count,
                "actual": stat.total_count,
                "passed": stat.total_count == stat.expected_count,
            }
        )
        checks.append(
            {
                "object": spec.name,
                "check": "active_equals_total",
                "expected": stat.total_count,
                "actual": stat.active_count,
                "passed": stat.active_count == stat.total_count,
            }
        )
        checks.append(
            {
                "object": spec.name,
                "check": "no_orphan_rows",
                "expected": 0,
                "actual": stat.orphan_count,
                "passed": stat.orphan_count == 0,
            }
        )
        checks.append(
            {
                "object": spec.name,
                "check": "pii_hit_count_is_zero",
                "expected": 0,
                "actual": stat.pii_hit_count,
                "passed": stat.pii_hit_count == 0,
            }
        )

    dataset_hash = hashlib.sha256(
        "".join(
            f"{c['object']}:{c['table_sha256']}\n" for c in sorted(columns, key=lambda c: c["object"])
        ).encode("utf-8")
    ).hexdigest()

    stats: dict[str, Any] = {
        "environment": environment,
        "schema": writer.schema,
        "schema_revision": schema_revision,
        "seed": seed,
        "profile_sha256": profile_sha256,
        "dataset_sha256": dataset_hash,
        "pii_hit_count": sum(c["pii_hit_count"] for c in columns),
        "failed_checks": sum(1 for c in checks if not c["passed"]),
        "total_rows": sum(c["total_count"] for c in columns),
        "checks": checks,
        "columns": columns,
    }
    if generated_at is not None:
        stats["generated_at"] = generated_at
    if elapsed_seconds is not None:
        stats["elapsed_seconds"] = round(elapsed_seconds, 3)
    return stats
