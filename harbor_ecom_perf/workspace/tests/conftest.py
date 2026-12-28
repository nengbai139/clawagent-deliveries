"""Pytest fixtures for a Harbor ecom-perf workspace.

Usage (inside the running compose network):
    DATABASE_URL=postgresql+psycopg2://harbor:harbor@127.0.0.1:5432/harbor_ecom \
    REDIS_URL=redis://127.0.0.1:6379/0 \
    pytest workspace/tests
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from uuid import uuid4

import pytest

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg2://harbor:harbor@127.0.0.1:5432/harbor_ecom",
)
os.environ.setdefault("DATABASE_URL", DATABASE_URL)


@pytest.fixture()
def order_factory():
    from fastapi.testclient import TestClient

    from src.main import app

    client = TestClient(app)

    def _make(product_ids=None, **overrides):
        payload = {
            "order_id": str(uuid4()),
            "user_id": 1,
            "product_ids": product_ids or [1, 2],
            "amount_cents": sum(1000 + ((pid * 137) % 5000) for pid in (product_ids or [1, 2])),
            **overrides,
        }
        return client.post("/api/orders", json=payload)

    return _make
