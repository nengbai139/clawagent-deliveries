"""POST /api/orders -- reference solution.

Optimizations over the baseline:
1. Inventory (price + stock) is cached in one Redis hash and decremented
   atomically with a Lua script; the common path avoids SELECT ... FOR UPDATE
   and per-product round trips.
2. order_items are written with one psycopg2 execute_values bulk INSERT, and
   product stock is decremented with one set-based UPDATE ... ANY(array) that
   locks rows in ascending product_id order (deadlock-free).
3. SQLAlchemy's pool is sized to 20 connections (see ../db.py) and the hot
   path uses a pooled raw connection to avoid ORM/session overhead.
4. The response is emitted as JSON directly to avoid an extra validation pass;
   the fields are identical to the baseline contract.

The database transaction commits atomically per order; any failure after the
Redis decrement restores the Redis stock before returning.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List

import psycopg2
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from psycopg2.extras import execute_values

from ..db import engine
from ..redis_client import get_raw_redis
from ..schemas import OrderCreate

router = APIRouter(prefix="/api", tags=["orders"])

PRODUCTS_HASH = "ecom:products"
USER_KEY_PREFIX = "ecom:user:"
USER_TTL_SECONDS = 3600

# KEYS[1] = products hash; ARGV = product ids.
# Returns 0 when every stock field was >= 1 (and decremented them), otherwise
# the 1-based index of the first product with insufficient stock.
_DECREMENT_LUA = """
local hash = KEYS[1]
for i = 1, #ARGV do
  local value = redis.call('HGET', hash, 'stock:' .. ARGV[i])
  if (not value) or tonumber(value) < 1 then
    return i
  end
end
for i = 1, #ARGV do
  redis.call('HINCRBY', hash, 'stock:' .. ARGV[i], -1)
end
return 0
"""

# Locks matching product rows in ascending product_id order (Sort -> LockRows)
# so concurrent multi-product orders never deadlock. Returns the updated rows.
_UPDATE_STOCK_SQL = """
UPDATE products p
SET stock = p.stock - 1, updated_at = now()
FROM (
    SELECT product_id
    FROM products
    WHERE product_id = ANY(%s::bigint[]) AND stock >= 1
    ORDER BY product_id
    FOR UPDATE
) locked
WHERE p.product_id = locked.product_id
"""

_INSERT_ITEMS_SQL = (
    "INSERT INTO order_items (order_id, product_id, quantity, unit_price_cents) VALUES %s"
)


def _error(status: int, code: str, **extra) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, **extra})


def _ensure_user_exists(cursor, raw, user_id: int) -> None:
    key = f"{USER_KEY_PREFIX}{user_id}"
    if raw.get(key) == b"1":
        return
    cursor.execute("SELECT 1 FROM users WHERE user_id = %s", (user_id,))
    if cursor.fetchone() is None:
        raise _error(404, "user_not_found", user_id=user_id)
    raw.set(key, "1", ex=USER_TTL_SECONDS)


def _ensure_products_cached(cursor, raw, product_ids: List[int]) -> Dict[int, int]:
    """Return {product_id: price_cents}, warming the Redis hash on cache miss."""
    fields: List[str] = []
    for pid in product_ids:
        fields.append(f"price:{pid}")
        fields.append(f"stock:{pid}")
    values = raw.hmget(PRODUCTS_HASH, fields)
    missing = [
        pid
        for index, pid in enumerate(product_ids)
        if values[2 * index] is None or values[2 * index + 1] is None
    ]
    if missing:
        cursor.execute(
            "SELECT product_id, price_cents, stock FROM products "
            "WHERE product_id = ANY(%s::bigint[])",
            (sorted(set(missing)),),
        )
        rows = cursor.fetchall()
        found = {int(row[0]): (int(row[1]), int(row[2])) for row in rows}
        not_found = sorted(set(missing) - set(found))
        if not_found:
            raise _error(422, "product_not_found", product_id=not_found[0])
        pipe = raw.pipeline(transaction=False)
        for pid, (price_cents, stock) in found.items():
            pipe.hsetnx(PRODUCTS_HASH, f"price:{pid}", price_cents)
            pipe.hsetnx(PRODUCTS_HASH, f"stock:{pid}", stock)
        pipe.execute()
        values = raw.hmget(PRODUCTS_HASH, fields)
    return {pid: int(values[2 * index]) for index, pid in enumerate(product_ids)}


def _restore_stock(raw, product_ids: List[int]) -> None:
    pipe = raw.pipeline(transaction=False)
    for pid in product_ids:
        pipe.hincrby(PRODUCTS_HASH, f"stock:{pid}", 1)
    pipe.execute()


@router.post("/orders", status_code=201)
def create_order(payload: OrderCreate):
    order_id = payload.order_id
    created_at = payload.created_at or datetime.now(timezone.utc)
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    product_ids: List[int] = list(payload.product_ids)
    raw = get_raw_redis()

    connection = engine.raw_connection()
    cursor = connection.cursor()
    decremented = False
    try:
        _ensure_user_exists(cursor, raw, payload.user_id)
        prices = _ensure_products_cached(cursor, raw, product_ids)
        total_cents = sum(prices[pid] for pid in product_ids)
        if total_cents != payload.amount_cents:
            raise _error(
                422,
                "amount_mismatch",
                expected_amount_cents=total_cents,
                received_amount_cents=payload.amount_cents,
            )

        index = int(raw.eval(_DECREMENT_LUA, 1, PRODUCTS_HASH, *[str(pid) for pid in product_ids]))
        if index != 0:
            raise _error(422, "insufficient_stock", product_id=product_ids[index - 1])
        decremented = True

        try:
            cursor.execute(
                "INSERT INTO orders (order_id, user_id, amount_cents, status, created_at) "
                "VALUES (%s::uuid, %s, %s, 'created', %s)",
                (str(order_id), payload.user_id, total_cents, created_at),
            )
            cursor.execute(_UPDATE_STOCK_SQL, (product_ids,))
            if cursor.rowcount != len(product_ids):
                raise _error(422, "insufficient_stock")
            execute_values(
                cursor,
                _INSERT_ITEMS_SQL,
                [(str(order_id), pid, 1, prices[pid]) for pid in product_ids],
                page_size=len(product_ids),
            )
            connection.commit()
        except psycopg2.IntegrityError as exc:
            connection.rollback()
            _restore_stock(raw, product_ids)
            decremented = False
            if getattr(exc, "pgcode", None) == "23505":
                raise _error(409, "order_already_exists", order_id=str(order_id)) from exc
            raise
        except HTTPException:
            connection.rollback()
            _restore_stock(raw, product_ids)
            decremented = False
            raise
        except Exception:
            connection.rollback()
            _restore_stock(raw, product_ids)
            decremented = False
            raise
    except HTTPException:
        if decremented:
            _restore_stock(raw, product_ids)
        raise
    except Exception:
        connection.rollback()
        if decremented:
            _restore_stock(raw, product_ids)
        raise
    finally:
        cursor.close()
        connection.close()  # returns the connection to SQLAlchemy's pool

    return JSONResponse(
        status_code=201,
        content={
            "order_id": str(order_id),
            "user_id": payload.user_id,
            "product_ids": product_ids,
            "amount_cents": total_cents,
            "created_at": created_at.isoformat(),
        },
    )
