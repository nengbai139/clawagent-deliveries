"""Locust load profile for POST /api/orders.

Catalog and users are injected by grader/checks/capacity_check.py from the
seeded database (HARBOR_CATALOG_JSON / HARBOR_USERS_JSON), so the load
generator never contains answer-specific data.
"""
from __future__ import annotations

import json
import os
import random
import uuid

from locust import FastHttpUser, task


class OrderUser(FastHttpUser):
    wait_time = lambda self: 0  # noqa: E731 - saturate the connection pool

    def on_start(self):
        self.products = json.loads(os.environ["HARBOR_CATALOG_JSON"])
        self.users = json.loads(os.environ["HARBOR_USERS_JSON"])
        if not self.products or not self.users:
            raise RuntimeError("empty catalog/users passed by the grader")

    @task
    def create_order(self):
        chosen = random.sample(self.products, random.randint(1, min(5, len(self.products))))
        payload = {
            "order_id": str(uuid.uuid4()),
            "user_id": random.choice(self.users),
            "product_ids": [item["product_id"] for item in chosen],
            "amount_cents": sum(item["price_cents"] for item in chosen),
        }
        with self.client.post("/api/orders", json=payload, name="POST /api/orders", catch_response=True) as response:
            if response.status_code != 201:
                response.failure(f"status={response.status_code} body={response.text[:200]}")
