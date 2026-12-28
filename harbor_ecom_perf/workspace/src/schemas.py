"""Request/response contracts for POST /api/orders."""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class OrderCreate(BaseModel):
    order_id: UUID
    user_id: int = Field(gt=0)
    product_ids: List[int] = Field(min_length=1, max_length=50)
    amount_cents: int = Field(ge=0)
    created_at: Optional[datetime] = None

    @field_validator("product_ids")
    @classmethod
    def _unique_and_positive(cls, value: List[int]) -> List[int]:
        if len(set(value)) != len(value):
            raise ValueError("product_ids must not contain duplicates")
        if any(pid <= 0 for pid in value):
            raise ValueError("product_ids must all be positive")
        return value


class OrderResponse(BaseModel):
    order_id: UUID
    user_id: int
    product_ids: List[int]
    amount_cents: int
    created_at: datetime
