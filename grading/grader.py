"""判分器：按口径检查参考解产出的数据库状态。

口径（与 docs/orders/17387.md 对齐）：
* 5 张表齐全：tenants / users / plans / usage_events / billing_runs。
* 金额列声明为 NUMERIC(20,4)。
* usage_events 唯一约束包含 (tenant_id, event_id)。
* 无重复 (tenant_id, event_id)；billing_runs 每租户聚合与 usage_events 一致；
  金额差 > tolerance（默认 0.0001）判失败。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

EXPECTED_TABLES = ("billing_runs", "plans", "tenants", "usage_events", "users")
AMOUNT_COLUMNS = (
    ("plans", "unit_price"),
    ("usage_events", "amount"),
    ("billing_runs", "total_amount"),
)
DEFAULT_TOLERANCE = "0.0001"


@dataclass
class Check:
    name: str
    passed: bool
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "passed": self.passed, "detail": self.detail}


@dataclass
class GradeResult:
    passed: bool
    checks: list[Check] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "checks": [c.to_dict() for c in self.checks],
        }


def _to_decimal(value: Any) -> Decimal:
    return value if isinstance(value, Decimal) else Decimal(str(value))


def amounts_match(actual: Any, expected: Any, tolerance: Any = DEFAULT_TOLERANCE) -> bool:
    """金额差 <= tolerance 通过；差 > tolerance 判失败。"""
    diff = abs(_to_decimal(actual) - _to_decimal(expected))
    return diff <= _to_decimal(tolerance)


def grade(
    db: Any,
    tolerance: Any = DEFAULT_TOLERANCE,
    min_billing_runs: int = 1,
) -> GradeResult:
    checks: list[Check] = []

    tables = sorted(db.list_tables())
    expected = sorted(EXPECTED_TABLES)
    tables_ok = tables == expected
    checks.append(Check("tables_exact", tables_ok, f"tables={tables}"))

    if not tables_ok:
        for name in (
            "amount_columns_numeric_20_4",
            "usage_events_unique_tenant_event",
            "no_duplicate_usage_events",
            "billing_runs_present",
            "billing_totals_match_usage",
        ):
            checks.append(Check(name, False, "skipped: tables_exact failed"))
        return GradeResult(False, checks)

    # 金额列精度：NUMERIC(20,4)
    bad_types: list[str] = []
    for table, column in AMOUNT_COLUMNS:
        declared = db.column_types(table).get(column, "<missing>")
        if declared.lower() != "numeric(20,4)":
            bad_types.append(f"{table}.{column}={declared}")
    checks.append(
        Check(
            "amount_columns_numeric_20_4",
            not bad_types,
            "all numeric(20,4)" if not bad_types else f"unexpected: {bad_types}",
        )
    )

    # 去重约束
    uniques = db.unique_constraints("usage_events")
    has_unique = any(set(cols) == {"tenant_id", "event_id"} for cols in uniques)
    checks.append(
        Check(
            "usage_events_unique_tenant_event",
            has_unique,
            f"unique_constraints={uniques}",
        )
    )

    # 重复行
    dup_rows = db.fetchall(
        "SELECT tenant_id, event_id, COUNT(*) FROM usage_events "
        "GROUP BY tenant_id, event_id HAVING COUNT(*) > 1"
    )
    checks.append(
        Check(
            "no_duplicate_usage_events",
            len(dup_rows) == 0,
            f"duplicate_groups={len(dup_rows)}",
        )
    )

    # billing_runs 行数
    billing_count = db.count_rows("billing_runs")
    checks.append(
        Check(
            "billing_runs_present",
            billing_count >= min_billing_runs,
            f"billing_runs={billing_count} min={min_billing_runs}",
        )
    )

    # 每租户聚合对账（金额差 > tolerance 判失败）
    mismatches: list[str] = []
    tenants_with_events = [
        row[0]
        for row in db.fetchall(
            "SELECT DISTINCT tenant_id FROM usage_events ORDER BY tenant_id"
        )
    ]
    billing_rows = db.fetchall(
        "SELECT tenant_id, event_count, total_amount FROM billing_runs"
    )
    billing_by_tenant = {row[0]: (row[1], row[2]) for row in billing_rows}
    for tenant_id in tenants_with_events:
        if tenant_id not in billing_by_tenant:
            mismatches.append(f"{tenant_id}: missing billing_run")
            continue
        expected_count = db.fetchone(
            "SELECT COUNT(*) FROM usage_events WHERE tenant_id = %s", (tenant_id,)
        )[0]
        expected_total = Decimal(0)
        for amount, _currency in db.fetchall(
            "SELECT amount, currency FROM usage_events WHERE tenant_id = %s", (tenant_id,)
        ):
            expected_total += _to_decimal(amount)
        actual_count, actual_total = billing_by_tenant[tenant_id]
        if int(actual_count) != int(expected_count):
            mismatches.append(
                f"{tenant_id}: event_count {actual_count} != {expected_count}"
            )
        if not amounts_match(actual_total, expected_total, tolerance):
            mismatches.append(
                f"{tenant_id}: total_amount {actual_total} != {expected_total} "
                f"(tolerance={tolerance})"
            )
    for extra_tenant in set(billing_by_tenant) - set(tenants_with_events):
        mismatches.append(f"{extra_tenant}: billing_run without usage_events")
    checks.append(
        Check(
            "billing_totals_match_usage",
            not mismatches,
            "ok" if not mismatches else "; ".join(sorted(mismatches)),
        )
    )

    return GradeResult(all(c.passed for c in checks), checks)
