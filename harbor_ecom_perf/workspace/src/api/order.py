"""POST /api/orders -- baseline implementation (deliberately unoptimized).

Per request it issues one SELECT ... FOR UPDATE, one UPDATE and one INSERT per
product, then inserts the order and every order_item row one at a time. It uses
no cache and the default SQLAlchemy connection pool. This is the baseline used
for the "empty submission" check: it is correct but does not meet the capacity
thresholds.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, HTTPException

from ..db import SessionLocal
from ..models import Order, OrderItem, Product, User
from ..schemas import OrderCreate, OrderResponse

router = APIRouter(prefix="/api", tags=["orders"])


def _error(status: int, code: str, **extra) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, **extra})


@router.post("/orders", status_code=201, response_model=OrderResponse)
def create_order(payload: OrderCreate):
    order_id = payload.order_id
    created_at = payload.created_at or datetime.now(timezone.utc)
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    product_ids: List[int] = list(payload.product_ids)

    with SessionLocal() as session:
        try:
            user = session.get(User, payload.user_id)
            if user is None:
                raise _error(404, "user_not_found", user_id=payload.user_id)

            total_cents = 0
            unit_prices: List[tuple[int, int]] = []
            for pid in product_ids:
                product = (
                    session.query(Product)
                    .filter(Product.product_id == pid)
                    .with_for_update()
                    .one_or_none()
                )
                if product is None:
                    raise _error(422, "product_not_found", product_id=pid)
                if product.stock < 1:
                    raise _error(422, "insufficient_stock", product_id=pid)
                total_cents += product.price_cents
                unit_prices.append((pid, product.price_cents))
                product.stock = product.stock - 1
                session.flush()

            if total_cents != payload.amount_cents:
                raise _error(
                    422,
                    "amount_mismatch",
                    expected_amount_cents=total_cents,
                    received_amount_cents=payload.amount_cents,
                )

            duplicate = (
                session.query(Order.id)
                .filter(Order.order_id == order_id)
                .one_or_none()
            )
            if duplicate is not None:
                raise _error(409, "order_already_exists", order_id=str(order_id))

            session.add(
                Order(
                    order_id=order_id,
                    user_id=payload.user_id,
                    amount_cents=total_cents,
                    status="created",
                    created_at=created_at,
                )
            )
            session.flush()

            for pid, price_cents in unit_prices:
                session.add(
                    OrderItem(
                        order_id=order_id,
                        product_id=pid,
                        quantity=1,
                        unit_price_cents=price_cents,
                    )
                )
                session.flush()

            session.commit()
        except HTTPException:
            session.rollback()
            raise
        except Exception:
            session.rollback()
            raise

    return OrderResponse(
        order_id=order_id,
        user_id=payload.user_id,
        product_ids=product_ids,
        amount_cents=total_cents,
        created_at=created_at,
    )
