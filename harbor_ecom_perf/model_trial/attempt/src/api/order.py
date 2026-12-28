"""Model trial attempt (order 17032) -- SQLAlchemy Session based solution.

Independent attempt produced during the pre-delivery model trial: keeps the
Session/ORM response path, adds a Redis inventory cache with Lua decrement,
bulk order_items insert, sorted row locking and a 20-connection pool.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List

from fastapi import APIRouter, HTTPException
from sqlalchemy import insert, select
from sqlalchemy.exc import IntegrityError

from ..db import SessionLocal
from ..models import Order, OrderItem, Product, User
from ..redis_client import get_raw_redis
from ..schemas import OrderCreate, OrderResponse

router = APIRouter(prefix="/api", tags=["orders"])
PRODUCTS_HASH = "ecom:products"
USER_KEY_PREFIX = "ecom:user:"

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


def _error(status: int, code: str, **extra) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, **extra})


def _restore_stock(raw, product_ids: List[int]) -> None:
    pipe = raw.pipeline(transaction=False)
    for pid in product_ids:
        pipe.hincrby(PRODUCTS_HASH, f"stock:{pid}", 1)
    pipe.execute()


@router.post("/orders", status_code=201, response_model=OrderResponse)
def create_order(payload: OrderCreate):
    order_id = payload.order_id
    created_at = payload.created_at or datetime.now(timezone.utc)
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    product_ids: List[int] = list(payload.product_ids)
    raw = get_raw_redis()

    with SessionLocal() as session:
        decremented = False
        try:
            if raw.get(f"{USER_KEY_PREFIX}{payload.user_id}") != b"1":
                found = session.execute(
                    select(User.user_id).where(User.user_id == payload.user_id)
                ).scalar_one_or_none()
                if found is None:
                    raise _error(404, "user_not_found", user_id=payload.user_id)
                raw.set(f"{USER_KEY_PREFIX}{payload.user_id}", "1", ex=3600)

            fields = []
            for pid in product_ids:
                fields.extend([f"price:{pid}", f"stock:{pid}"])
            values = raw.hmget(PRODUCTS_HASH, fields)
            missing = [
                pid
                for i, pid in enumerate(product_ids)
                if values[2 * i] is None or values[2 * i + 1] is None
            ]
            if missing:
                rows = session.execute(
                    select(Product.product_id, Product.price_cents, Product.stock).where(
                        Product.product_id.in_(sorted(set(missing)))
                    )
                ).all()
                found_map = {int(r[0]): (int(r[1]), int(r[2])) for r in rows}
                absent = sorted(set(missing) - set(found_map))
                if absent:
                    raise _error(422, "product_not_found", product_id=absent[0])
                pipe = raw.pipeline(transaction=False)
                for pid, (price, stock) in found_map.items():
                    pipe.hsetnx(PRODUCTS_HASH, f"price:{pid}", price)
                    pipe.hsetnx(PRODUCTS_HASH, f"stock:{pid}", stock)
                pipe.execute()
                values = raw.hmget(PRODUCTS_HASH, fields)
            prices: Dict[int, int] = {
                pid: int(values[2 * i]) for i, pid in enumerate(product_ids)
            }
            total_cents = sum(prices[pid] for pid in product_ids)
            if total_cents != payload.amount_cents:
                raise _error(
                    422,
                    "amount_mismatch",
                    expected_amount_cents=total_cents,
                    received_amount_cents=payload.amount_cents,
                )

            result = int(raw.eval(_DECREMENT_LUA, 1, PRODUCTS_HASH, *[str(p) for p in product_ids]))
            if result != 0:
                raise _error(422, "insufficient_stock", product_id=product_ids[result - 1])
            decremented = True
            try:
                session.execute(
                    insert(Order).values(
                        order_id=order_id,
                        user_id=payload.user_id,
                        amount_cents=total_cents,
                        status="created",
                        created_at=created_at,
                    )
                )
                rowcount = session.connection().exec_driver_sql(
                    "UPDATE products p SET stock = p.stock - 1, updated_at = now() "
                    "FROM (SELECT product_id FROM products "
                    "WHERE product_id = ANY(%s::bigint[]) AND stock >= 1 "
                    "ORDER BY product_id FOR UPDATE) locked "
                    "WHERE p.product_id = locked.product_id",
                    (product_ids,),
                ).rowcount
                if rowcount != len(product_ids):
                    raise _error(422, "insufficient_stock")
                session.execute(
                    insert(OrderItem),
                    [
                        {
                            "order_id": order_id,
                            "product_id": pid,
                            "quantity": 1,
                            "unit_price_cents": prices[pid],
                        }
                        for pid in product_ids
                    ],
                )
                session.commit()
                decremented = False
            except IntegrityError as exc:
                session.rollback()
                if getattr(getattr(exc, "orig", None), "pgcode", None) == "23505":
                    raise _error(409, "order_already_exists", order_id=str(order_id)) from exc
                raise
            except HTTPException:
                session.rollback()
                raise
            except Exception:
                session.rollback()
                raise
            finally:
                if decremented:
                    _restore_stock(raw, product_ids)
        except HTTPException:
            raise

    return OrderResponse(
        order_id=order_id,
        user_id=payload.user_id,
        product_ids=product_ids,
        amount_cents=total_cents,
        created_at=created_at,
    )
