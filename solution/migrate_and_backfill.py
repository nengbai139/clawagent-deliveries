"""参考解：执行迁移 SQL + 幂等回填 usage_events 并生成 billing_runs。

运行：
    python3 -m solution.migrate_and_backfill
    PIPELINE_BACKEND=postgres PIPELINE_DSN=postgresql://... python3 -m solution.migrate_and_backfill

口径：
* 去重键 `(tenant_id, event_id)`：同键重复事件计 0 次（Python 预去重 + DB
  `UNIQUE (tenant_id, event_id)` + `ON CONFLICT (tenant_id, event_id) DO NOTHING`）。
* 金额 `NUMERIC(20,4)`：`quantize_amount` 用 `Decimal` + `ROUND_HALF_UP` 保留 4 位。
* 同租户写入 `billing_runs` 前先 `SELECT id FROM tenants WHERE id = %s FOR UPDATE`
  串行化；`lock_timeout` 取自 `PIPELINE_LOCK_TIMEOUT_MS`。
* 全部可调参数来自 `solution/config.py`（环境变量 `PIPELINE_*`），本文件不写死。
"""

from __future__ import annotations

import json
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from solution.config import PipelineSettings
from solution.db import connect

INSERT_TENANT_SQL = (
    "INSERT INTO tenants (id, name, status, created_at) "
    "VALUES (%s, %s, %s, %s) ON CONFLICT (id) DO NOTHING"
)
INSERT_PLAN_SQL = (
    "INSERT INTO plans (id, tenant_id, code, unit_price, currency, created_at) "
    "VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING"
)
INSERT_USER_SQL = (
    "INSERT INTO users (id, tenant_id, email, created_at) "
    "VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING"
)
INSERT_EVENT_SQL = (
    "INSERT INTO usage_events "
    "(id, tenant_id, event_id, user_id, plan_code, quantity, amount, currency, occurred_at, created_at) "
    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
    "ON CONFLICT (tenant_id, event_id) DO NOTHING"
)
LOCK_TENANT_SQL = "SELECT id FROM tenants WHERE id = %s FOR UPDATE"
SELECT_TENANTS_WITH_EVENTS_SQL = (
    "SELECT DISTINCT tenant_id FROM usage_events ORDER BY tenant_id"
)
SELECT_TENANT_EVENTS_SQL = (
    "SELECT amount, currency FROM usage_events WHERE tenant_id = %s ORDER BY event_id"
)
UPSERT_BILLING_SQL = (
    "INSERT INTO billing_runs "
    "(id, tenant_id, period_start, period_end, event_count, total_amount, currency, status, created_at) "
    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
    "ON CONFLICT (tenant_id, period_start, period_end) DO UPDATE SET "
    "event_count = EXCLUDED.event_count, "
    "total_amount = EXCLUDED.total_amount, "
    "currency = EXCLUDED.currency, "
    "status = EXCLUDED.status"
)


def quantize_amount(value: Any, scale: int) -> Decimal:
    """按 scale 位小数四舍五入（HALF_UP）。"""
    quantum = Decimal(10) ** (-scale)
    return Decimal(str(value)).quantize(quantum, rounding=ROUND_HALF_UP)


def compute_amount(quantity: Any, unit_price: Any, scale: int) -> Decimal:
    """事件金额 = quantity * unit_price，再四舍五入到 scale 位。"""
    raw = Decimal(str(quantity)) * Decimal(str(unit_price))
    return quantize_amount(raw, scale)


def load_seed(path: Path | str) -> dict[str, Any]:
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("seed 文件顶层必须是 JSON object")
    return data


def build_plan_index(
    plans: Iterable[Mapping[str, Any]], scale: int
) -> dict[tuple[str, str], tuple[Decimal, str]]:
    """(tenant_id, plan_code) -> (unit_price, currency)。"""
    index: dict[tuple[str, str], tuple[Decimal, str]] = {}
    for plan in plans:
        price = quantize_amount(plan["unit_price"], scale)
        index[(str(plan["tenant_id"]), str(plan["code"]))] = (price, str(plan["currency"]))
    return index


def prepare_events(
    events: Iterable[Mapping[str, Any]],
    plan_index: Mapping[tuple[str, str], tuple[Decimal, str]],
    scale: int,
) -> tuple[list[dict[str, Any]], int, int]:
    """校验/去重/计金额；返回 (可插入事件, 重复数, 错误数)。"""
    seen: set[tuple[str, str]] = set()
    prepared: list[dict[str, Any]] = []
    duplicates = 0
    errors = 0
    for raw in events:
        try:
            tenant_id = str(raw["tenant_id"])
            event_id = str(raw["event_id"])
            plan_code = str(raw["plan_code"])
            quantity = Decimal(str(raw["quantity"]))
            occurred_at = str(raw["occurred_at"])
            if quantity <= 0:
                raise ValueError
            unit_price, currency = plan_index[(tenant_id, plan_code)]
        except (KeyError, TypeError, ValueError, ArithmeticError):
            errors += 1
            continue
        key = (tenant_id, event_id)
        if key in seen:
            duplicates += 1
            continue
        seen.add(key)
        user_id = raw.get("user_id")
        prepared.append(
            {
                "id": f"evt:{tenant_id}:{event_id}",
                "tenant_id": tenant_id,
                "event_id": event_id,
                "user_id": None if user_id is None else str(user_id),
                "plan_code": plan_code,
                "quantity": quantity,
                "amount": compute_amount(quantity, unit_price, scale),
                "currency": currency,
                "occurred_at": occurred_at,
            }
        )
    return prepared, duplicates, errors


def upsert_dimensions(
    db: Any, seed: Mapping[str, Any], settings: PipelineSettings
) -> dict[str, int]:
    """写入 tenants / plans / users（幂等）。"""
    created_at = settings.period_start
    counts = {"tenants": 0, "plans": 0, "users": 0}
    for tenant in seed.get("tenants", []):
        counts["tenants"] += db.execute(
            INSERT_TENANT_SQL,
            (str(tenant["id"]), str(tenant["name"]), str(tenant["status"]), created_at),
        )
    for plan in seed.get("plans", []):
        counts["plans"] += db.execute(
            INSERT_PLAN_SQL,
            (
                str(plan["id"]),
                str(plan["tenant_id"]),
                str(plan["code"]),
                quantize_amount(plan["unit_price"], settings.amount_scale),
                str(plan["currency"]),
                created_at,
            ),
        )
    for user in seed.get("users", []):
        counts["users"] += db.execute(
            INSERT_USER_SQL,
            (str(user["id"]), str(user["tenant_id"]), str(user["email"]), created_at),
        )
    return counts


def migrate_up(db: Any, settings: PipelineSettings) -> int:
    """执行 001_up.sql，返回库中表数量。"""
    script = settings.up_sql_path.read_text(encoding="utf-8")
    db.execute_script(script)
    db.commit()
    return len(db.list_tables())


def migrate_down(db: Any, settings: PipelineSettings) -> int:
    """执行 001_down.sql，返回库中剩余表数量。"""
    script = settings.down_sql_path.read_text(encoding="utf-8")
    db.execute_script(script)
    db.commit()
    return len(db.list_tables())


def _upsert_billing_runs(db: Any, settings: PipelineSettings) -> int:
    """逐租户 FOR UPDATE 加锁 → 聚合 → upsert billing_runs。"""
    tenant_rows = db.fetchall(SELECT_TENANTS_WITH_EVENTS_SQL)
    for (tenant_id,) in tenant_rows:
        locked = db.fetchone(LOCK_TENANT_SQL, (tenant_id,))
        if locked is None:
            raise RuntimeError
        event_rows = db.fetchall(SELECT_TENANT_EVENTS_SQL, (tenant_id,))
        total = Decimal(0)
        currency = str(event_rows[0][1]).strip()
        for amount, _code in event_rows:
            total += quantize_amount(amount, settings.amount_scale)
        total = quantize_amount(total, settings.amount_scale)
        run_id = f"br:{tenant_id}:{settings.period_start}"
        db.execute(
            UPSERT_BILLING_SQL,
            (
                run_id,
                str(tenant_id),
                settings.period_start,
                settings.period_end,
                len(event_rows),
                total,
                currency,
                "completed",
                settings.period_start,
            ),
        )
    return db.count_rows("billing_runs")


def backfill(
    db: Any, seed: Mapping[str, Any], settings: PipelineSettings
) -> dict[str, Any]:
    """幂等回填：维度写入 + usage_events 去重插入 + billing_runs 聚合。"""
    try:
        db.set_lock_timeout_ms(settings.lock_timeout_ms)
        plan_index = build_plan_index(seed.get("plans", []), settings.amount_scale)
        prepared, input_duplicates, errors = prepare_events(
            seed.get("usage_events", []), plan_index, settings.amount_scale
        )
        dimensions = upsert_dimensions(db, seed, settings)

        inserted = 0
        db_duplicates = 0
        batches = 0
        for start in range(0, len(prepared), settings.batch_size):
            chunk = prepared[start : start + settings.batch_size]
            batches += 1
            for event in chunk:
                affected = db.execute(
                    INSERT_EVENT_SQL,
                    (
                        event["id"],
                        event["tenant_id"],
                        event["event_id"],
                        event["user_id"],
                        event["plan_code"],
                        event["quantity"],
                        event["amount"],
                        event["currency"],
                        event["occurred_at"],
                        event["occurred_at"],
                    ),
                )
                if affected:
                    inserted += 1
                else:
                    db_duplicates += 1

        billing_runs = _upsert_billing_runs(db, settings)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {
        "backend": db.backend_name,
        "inserted": inserted,
        "duplicates_skipped": input_duplicates + db_duplicates,
        "errors": errors,
        "batches": batches,
        "billing_runs": billing_runs,
        "dimensions_inserted": dimensions,
    }


def run(
    settings: PipelineSettings,
    seed: Mapping[str, Any] | None = None,
    db: Any | None = None,
) -> dict[str, Any]:
    """执行迁移 + 回填（迁移 SQL 幂等，可整轮重复执行）。"""
    own_connection = db is None
    connection = connect(settings) if own_connection else db
    try:
        tables = migrate_up(connection, settings)
        payload = load_seed(settings.seed_path) if seed is None else dict(seed)
        result = backfill(connection, payload, settings)
        result["tables"] = tables
        return result
    finally:
        if own_connection:
            connection.close()


def main() -> int:
    settings = PipelineSettings.from_env()
    result = run(settings)
    print(f"migrate: {result['tables']} tables created")
    print(
        f"backfill: {result['inserted']} rows inserted, "
        f"{result['duplicates_skipped']} duplicates skipped, "
        f"{result['errors']} errors"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
