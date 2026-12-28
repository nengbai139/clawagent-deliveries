"""Correctness check for the ecom-perf task.

Verifies the schema contract (tables/columns/unique constraint), the success
path response fields and persistence, stock decrement, and the required
error paths (duplicate order_id -> 409, insufficient stock -> 422,
amount mismatch -> 422, unknown user -> 404, unknown product -> 422).
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List
from uuid import uuid4

import httpx
import redis
from sqlalchemy import create_engine, text

EXPECTED_COLUMNS = {
    "users": {"user_id", "display_name", "created_at"},
    "products": {"product_id", "sku", "name", "price_cents", "stock", "updated_at"},
    "orders": {"id", "order_id", "user_id", "amount_cents", "status", "created_at"},
    "order_items": {
        "item_id",
        "order_id",
        "product_id",
        "quantity",
        "unit_price_cents",
    },
}


class CheckRecorder:
    def __init__(self) -> None:
        self.results: List[Dict[str, Any]] = []

    def check(self, name: str, ok: bool, detail: Any = None) -> None:
        self.results.append({"name": name, "passed": bool(ok), "detail": detail})

    @property
    def passed(self) -> bool:
        return bool(self.results) and all(item["passed"] for item in self.results)

    def to_dict(self) -> Dict[str, Any]:
        return {"passed": self.passed, "checks": self.results}


def _detail(response: httpx.Response) -> Any:
    try:
        return response.json()
    except Exception:
        return response.text[:300]


def _code(response: httpx.Response) -> Any:
    try:
        body = response.json()
    except Exception:
        return None
    detail = body.get("detail")
    if isinstance(detail, dict):
        return detail.get("code")
    if isinstance(detail, list):
        return "validation_error"
    return None


def run_correctness(host: str, database_url: str, redis_url: str) -> Dict[str, Any]:
    recorder = CheckRecorder()
    engine = create_engine(database_url, future=True)
    redis_client = redis.Redis.from_url(redis_url, socket_connect_timeout=2, socket_timeout=2)
    headers = {"accept": "application/json"}
    client = httpx.Client(base_url=host, timeout=10.0, headers=headers)

    try:
        health = client.get("/health")
        recorder.check("health_200", health.status_code == 200, health.text[:120])

        with engine.connect() as conn:
            columns_by_table: Dict[str, set] = {}
            for table in EXPECTED_COLUMNS:
                rows = conn.execute(
                    text(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_schema = 'public' AND table_name = :table"
                    ),
                    {"table": table},
                ).all()
                columns_by_table[table] = {row[0] for row in rows}
            missing = {
                table: sorted(cols - columns_by_table.get(table, set()))
                for table, cols in EXPECTED_COLUMNS.items()
                if cols - columns_by_table.get(table, set())
            }
            recorder.check("schema_columns_match", not missing, {"missing": missing})

            constraint = conn.execute(
                text(
                    "SELECT conname FROM pg_constraint "
                    "WHERE conname = 'uk_orders_order_id' AND contype = 'u'"
                )
            ).scalar_one_or_none()
            recorder.check("unique_constraint_uk_orders_order_id", constraint is not None, constraint)

            product_rows = conn.execute(
                text("SELECT product_id, price_cents, stock FROM products WHERE product_id <= 3 ORDER BY product_id")
            ).all()
            user_id = conn.execute(text("SELECT user_id FROM users ORDER BY user_id LIMIT 1")).scalar_one()

        if len(product_rows) < 3:
            recorder.check("seed_products_available", False, f"found {len(product_rows)}")
            return recorder.to_dict()
        recorder.check("seed_products_available", True, {"products": len(product_rows)})

        chosen = product_rows[:2]
        pids = [int(row[0]) for row in chosen]
        expected_amount = sum(int(row[1]) for row in chosen)
        stock_before = {int(row[0]): int(row[2]) for row in chosen}

        order_id = str(uuid4())
        created_at = datetime.now(timezone.utc).isoformat()
        payload = {
            "order_id": order_id,
            "user_id": int(user_id),
            "product_ids": pids,
            "amount_cents": expected_amount,
            "created_at": created_at,
        }
        response = client.post("/api/orders", json=payload)
        body = _detail(response)
        expected_keys = {"order_id", "user_id", "product_ids", "amount_cents", "created_at"}
        recorder.check(
            "create_order_201_fields",
            response.status_code == 201
            and isinstance(body, dict)
            and set(body.keys()) == expected_keys
            and body.get("order_id") == order_id
            and body.get("user_id") == int(user_id)
            and body.get("product_ids") == pids
            and body.get("amount_cents") == expected_amount,
            {"status": response.status_code, "body": body},
        )

        with engine.connect() as conn:
            order_row = conn.execute(
                text(
                    "SELECT user_id, amount_cents FROM orders WHERE order_id = CAST(:oid AS uuid)"
                ),
                {"oid": order_id},
            ).one_or_none()
            item_rows = conn.execute(
                text(
                    "SELECT product_id, quantity, unit_price_cents FROM order_items "
                    "WHERE order_id = CAST(:oid AS uuid) ORDER BY product_id"
                ),
                {"oid": order_id},
            ).all()
            stock_after = {
                int(row[0]): int(row[1])
                for row in conn.execute(
                    text("SELECT product_id, stock FROM products WHERE product_id = ANY(:ids)"),
                    {"ids": pids},
                ).all()
            }
        recorder.check(
            "order_persisted_with_items",
            order_row is not None
            and int(order_row[0]) == int(user_id)
            and int(order_row[1]) == expected_amount
            and len(item_rows) == len(pids)
            and all(int(row[1]) == 1 for row in item_rows),
            {"order": order_row is not None, "items": [list(row) for row in item_rows]},
        )
        recorder.check(
            "stock_decremented_once",
            all(stock_after[pid] == stock_before[pid] - 1 for pid in pids),
            {"before": stock_before, "after": stock_after},
        )

        duplicate = client.post("/api/orders", json=payload)
        recorder.check(
            "duplicate_order_409",
            duplicate.status_code == 409 and _code(duplicate) == "order_already_exists",
            {"status": duplicate.status_code, "body": _detail(duplicate)},
        )
        with engine.connect() as conn:
            count = conn.execute(
                text("SELECT count(*) FROM orders WHERE order_id = CAST(:oid AS uuid)"),
                {"oid": order_id},
            ).scalar_one()
            stock_after_dup = {
                int(row[0]): int(row[1])
                for row in conn.execute(
                    text("SELECT product_id, stock FROM products WHERE product_id = ANY(:ids)"),
                    {"ids": pids},
                ).all()
            }
        recorder.check(
            "duplicate_has_no_side_effects",
            int(count) == 1 and stock_after_dup == stock_after,
            {"orders_for_id": int(count), "stock": stock_after_dup},
        )

        # Amount mismatch -> 422, no order/stock change.
        mismatch_payload = {
            **payload,
            "order_id": str(uuid4()),
            "amount_cents": expected_amount + 1,
        }
        mismatch = client.post("/api/orders", json=mismatch_payload)
        recorder.check(
            "amount_mismatch_422",
            mismatch.status_code == 422 and _code(mismatch) == "amount_mismatch",
            {"status": mismatch.status_code, "body": _detail(mismatch)},
        )

        # Insufficient stock -> 422, no stock change (flush cache so both
        # baseline and cached reference observe stock=0).
        zero_pid = pids[0]
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE products SET stock = 0 WHERE product_id = :pid"),
                {"pid": zero_pid},
            )
        redis_client.flushdb()
        insufficient_payload = {
            "order_id": str(uuid4()),
            "user_id": int(user_id),
            "product_ids": [zero_pid],
            "amount_cents": int(chosen[0][1]),
        }
        insufficient = client.post("/api/orders", json=insufficient_payload)
        recorder.check(
            "insufficient_stock_422",
            insufficient.status_code == 422 and _code(insufficient) == "insufficient_stock",
            {"status": insufficient.status_code, "body": _detail(insufficient)},
        )
        with engine.connect() as conn:
            stock_zero = conn.execute(
                text("SELECT stock FROM products WHERE product_id = :pid"), {"pid": zero_pid}
            ).scalar_one()
            orphan = conn.execute(
                text(
                    "SELECT count(*) FROM orders WHERE order_id = CAST(:oid AS uuid)"
                ),
                {"oid": insufficient_payload["order_id"]},
            ).scalar_one()
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE products SET stock = :stock WHERE product_id = :pid"),
                {"stock": stock_before[zero_pid], "pid": zero_pid},
            )
        redis_client.flushdb()
        recorder.check(
            "insufficient_stock_no_side_effects",
            int(stock_zero) == 0 and int(orphan) == 0,
            {"stock": int(stock_zero), "orders_for_id": int(orphan)},
        )

        unknown_user = client.post(
            "/api/orders",
            json={
                "order_id": str(uuid4()),
                "user_id": 99999999,
                "product_ids": [pids[0]],
                "amount_cents": int(chosen[0][1]),
            },
        )
        recorder.check(
            "unknown_user_404",
            unknown_user.status_code == 404 and _code(unknown_user) == "user_not_found",
            {"status": unknown_user.status_code, "body": _detail(unknown_user)},
        )

        unknown_product = client.post(
            "/api/orders",
            json={
                "order_id": str(uuid4()),
                "user_id": int(user_id),
                "product_ids": [99999999],
                "amount_cents": 1000,
            },
        )
        recorder.check(
            "unknown_product_422",
            unknown_product.status_code == 422 and _code(unknown_product) == "product_not_found",
            {"status": unknown_product.status_code, "body": _detail(unknown_product)},
        )

        validation = client.post(
            "/api/orders",
            json={
                "order_id": str(uuid4()),
                "user_id": int(user_id),
                "product_ids": [],
                "amount_cents": 0,
            },
        )
        recorder.check(
            "validation_error_422",
            validation.status_code == 422 and _code(validation) == "validation_error",
            {"status": validation.status_code, "body": _detail(validation)},
        )
    except Exception as exc:  # pragma: no cover - harness failure path
        recorder.check("correctness_check_exception", False, repr(exc))
    finally:
        client.close()
        engine.dispose()
        redis_client.close()
    return recorder.to_dict()
