import copy
import json
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import perf_check  # noqa: E402

LEGACY_SKUS = {"P-001", "P-002", "P-003", "P-004", "P-005"}
LEGACY_ORDER_NOS = {f"SO-2024-000{i}" for i in range(1, 7)}
VALID_STATUSES = {"PENDING", "PAID", "SHIPPED", "CANCELLED"}
ORDER_REQUIRED_KEYS = {
    "id", "orderNo", "customerName", "customerPhone",
    "totalCents", "status", "createdAt", "items",
}
ITEM_REQUIRED_KEYS = {
    "id", "productId", "productName", "unitPriceCents", "quantity", "lineTotalCents",
}


def get_products(api):
    resp = requests.get(api.base_url + "/api/products", timeout=10)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert isinstance(data, list)
    return data


def get_orders(api):
    resp = requests.get(api.base_url + "/api/orders", timeout=10)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert isinstance(data, list)
    return data


def post_order(api, payload):
    return requests.post(api.base_url + "/api/orders", json=payload, timeout=10)


def products_by_id(api):
    return {p["id"]: p for p in get_products(api)}


def order_row_count(sql, api):
    return int(sql.scalar(api.db_url, "SELECT COUNT(*) AS c FROM orders"))


def pick_products(api, min_stock=2, count=2):
    products = [p for p in get_products(api) if p["stock"] >= min_stock]
    products.sort(key=lambda p: (-p["stock"], p["id"]))
    assert len(products) >= count, f"need {count} active products with stock>={min_stock}, got {products}"
    return products[:count]


def valid_payload(products, quantities=None):
    if quantities is None:
        quantities = [1] * len(products)
    return {
        "customerName": "测试用户",
        "customerPhone": "13800001234",
        "items": [
            {"productId": p["id"], "quantity": q}
            for p, q in zip(products, quantities)
        ],
    }


def test_products_returns_only_active_sorted(api):
    products = get_products(api)
    assert len(products) >= 8, f"expected >=8 active products (4 legacy + >=4 seeded), got {len(products)}"
    ids = [p["id"] for p in products]
    assert ids == sorted(ids), f"products must be sorted by id asc: {ids}"
    skus = {p["sku"] for p in products}
    assert {"P-001", "P-002", "P-003", "P-004"}.issubset(skus), skus
    assert "P-005" not in skus, "inactive product P-005 must not be returned"
    for p in products:
        assert {"id", "sku", "name", "priceCents", "stock", "active"}.issubset(p.keys())
        assert p["active"] is True, f"inactive product returned: {p}"
        assert isinstance(p["priceCents"], int) and p["priceCents"] >= 0
        assert isinstance(p["stock"], int) and p["stock"] >= 0


def test_orders_contract_and_legacy_orders_preserved(api):
    orders = get_orders(api)
    assert len(orders) >= 8, f"expected 6 legacy + >=2 seed orders, got {len(orders)}"
    ids = [o["id"] for o in orders]
    assert ids == sorted(ids), f"orders must be sorted by id asc: {ids}"

    by_no = {}
    for order in orders:
        assert ORDER_REQUIRED_KEYS.issubset(order.keys()), order.keys()
        for legacy_key in ("productId", "productName", "unitPriceCents", "quantity"):
            assert legacy_key not in order, f"legacy flat field {legacy_key!r} still in order {order['orderNo']}"
        assert order["status"] in VALID_STATUSES, order["status"]
        datetime.fromisoformat(order["createdAt"])
        items = order["items"]
        assert isinstance(items, list) and len(items) >= 1, f"{order['orderNo']} items empty"
        item_total = 0
        for item in items:
            assert ITEM_REQUIRED_KEYS.issubset(item.keys()), item.keys()
            assert item["quantity"] >= 1
            assert item["lineTotalCents"] == item["unitPriceCents"] * item["quantity"]
            item_total += item["lineTotalCents"]
        assert order["totalCents"] == item_total, (
            f"{order['orderNo']} totalCents {order['totalCents']} != items sum {item_total}"
        )
        by_no[order["orderNo"]] = order

    assert LEGACY_ORDER_NOS.issubset(by_no.keys()), LEGACY_ORDER_NOS - set(by_no)
    legacy_2 = by_no["SO-2024-0002"]
    assert legacy_2["status"] == "PENDING", legacy_2
    assert len(legacy_2["items"]) == 1
    assert legacy_2["items"][0]["productName"] == "手冲咖啡豆"

    legacy_5 = by_no["SO-2024-0005"]
    assert legacy_5["status"] == "SHIPPED"
    item5 = legacy_5["items"][0]
    assert item5["productName"] == "陶瓷马克杯"
    assert item5["unitPriceCents"] == 1260, "legacy historical price must be preserved"
    assert item5["quantity"] == 1 and item5["lineTotalCents"] == 1260
    assert legacy_5["totalCents"] == 1260

    seed_multi = [
        no for no, o in by_no.items()
        if no not in LEGACY_ORDER_NOS and len(o["items"]) >= 2
    ]
    assert len(seed_multi) >= 2, f"V3 must seed >=2 multi-item orders, got {seed_multi}"


def test_get_order_detail_and_404(api):
    resp = requests.get(api.base_url + "/api/orders/SO-2024-0002", timeout=10)
    assert resp.status_code == 200, resp.text
    order = resp.json()
    assert order["orderNo"] == "SO-2024-0002"
    assert order["status"] == "PENDING"
    assert len(order["items"]) == 1
    assert order["items"][0]["lineTotalCents"] == 2580

    missing = requests.get(api.base_url + "/api/orders/NO-SUCH-ORDER", timeout=10)
    assert missing.status_code == 404, missing.text
    body = missing.json()
    assert body.get("error") == "not_found", body
    assert body.get("message")


def test_create_order_success_multi_item_and_persists(api, sql):
    p1, p2 = pick_products(api, min_stock=3, count=2)
    before = products_by_id(api)
    before_count = order_row_count(sql, api)
    payload = valid_payload([p1, p2], [1, 2])

    resp = post_order(api, payload)
    assert resp.status_code == 201, resp.text
    created = resp.json()

    assert isinstance(created.get("orderNo"), str)
    assert created["orderNo"].startswith("SO-")
    import re
    assert re.fullmatch(r"SO-[A-Z0-9-]+", created["orderNo"]), created["orderNo"]
    assert created["status"] == "PENDING"
    assert created["customerName"] == "测试用户"
    assert created["customerPhone"] == "13800001234"
    assert len(created["items"]) == 2
    items = {it["productId"]: it for it in created["items"]}
    assert set(items) == {p1["id"], p2["id"]}
    assert items[p1["id"]]["quantity"] == 1
    assert items[p1["id"]]["productName"] == p1["name"]
    assert items[p1["id"]]["unitPriceCents"] == p1["priceCents"]
    assert items[p1["id"]]["lineTotalCents"] == p1["priceCents"]
    assert items[p2["id"]]["quantity"] == 2
    assert items[p2["id"]]["lineTotalCents"] == p2["priceCents"] * 2
    expected_total = p1["priceCents"] + p2["priceCents"] * 2
    assert created["totalCents"] == expected_total
    for legacy_key in ("productId", "productName", "unitPriceCents", "quantity"):
        assert legacy_key not in created

    after = products_by_id(api)
    assert after[p1["id"]]["stock"] == before[p1["id"]]["stock"] - 1
    assert after[p2["id"]]["stock"] == before[p2["id"]]["stock"] - 2

    assert order_row_count(sql, api) == before_count + 1
    db_order = sql.query(
        api.db_url,
        f"SELECT id, order_no, customer_name, customer_phone, total_cents, status "
        f"FROM orders WHERE order_no = '{created['orderNo']}'",
    )
    assert len(db_order) == 1
    assert db_order[0]["total_cents"] == expected_total
    db_items = sql.query(
        api.db_url,
        f"SELECT product_id, unit_price_cents, quantity, line_total_cents "
        f"FROM order_items WHERE order_id = {db_order[0]['id']} ORDER BY id",
    )
    assert len(db_items) == 2
    assert sum(int(r["line_total_cents"]) for r in db_items) == expected_total

    detail = requests.get(api.base_url + f"/api/orders/{created['orderNo']}", timeout=10)
    assert detail.status_code == 200, detail.text
    assert detail.json()["orderNo"] == created["orderNo"]
    listed_nos = [o["orderNo"] for o in get_orders(api)]
    assert created["orderNo"] in listed_nos


def test_create_order_ignores_client_supplied_prices(api, sql):
    (product,) = pick_products(api, min_stock=2, count=1)
    payload = {
        "customerName": "篡改价测试",
        "customerPhone": "13800001235",
        "totalCents": 1,
        "items": [{
            "productId": product["id"],
            "productName": "伪造名称",
            "unitPriceCents": 1,
            "lineTotalCents": 1,
            "quantity": 1,
        }],
    }
    resp = post_order(api, payload)
    assert resp.status_code == 201, resp.text
    created = resp.json()
    assert created["totalCents"] == product["priceCents"], "server must compute total from DB price"
    assert created["items"][0]["unitPriceCents"] == product["priceCents"]
    assert created["items"][0]["productName"] == product["name"]
    db_item = sql.query(
        api.db_url,
        f"SELECT i.unit_price_cents, i.product_name FROM order_items i "
        f"JOIN orders o ON o.id = i.order_id WHERE o.order_no = '{created['orderNo']}'",
    )
    assert db_item[0]["unit_price_cents"] == product["priceCents"]


def test_create_order_validation_rejects(api, sql):
    p1, p2 = pick_products(api, min_stock=2, count=2)
    inactive_id = sql.scalar(api.db_url, "SELECT id FROM products WHERE sku = 'P-005'")
    assert inactive_id is not None
    base = valid_payload([p1], [1])
    before_count = order_row_count(sql, api)
    before_stock = products_by_id(api)[p1["id"]]["stock"]

    cases = []

    cases.append(("empty_items", {**copy.deepcopy(base), "items": []}))
    cases.append(("missing_items", {"customerName": "测试", "customerPhone": "13800001234"}))
    cases.append(("blank_name", {**copy.deepcopy(base), "customerName": "   "}))
    cases.append(("missing_phone", {"customerName": "测试", "items": copy.deepcopy(base["items"])}))
    cases.append(("bad_phone", {**copy.deepcopy(base), "customerPhone": "12345"}))
    cases.append(("qty_zero", valid_payload([p1], [0])))
    cases.append(("qty_100", valid_payload([p1], [100])))
    cases.append(("duplicate_product", {
        **copy.deepcopy(base),
        "items": [{"productId": p1["id"], "quantity": 1}, {"productId": p1["id"], "quantity": 1}],
    }))
    cases.append(("unknown_product", valid_payload([{"id": 99999999}], [1])))
    cases.append(("inactive_product", {**copy.deepcopy(base), "items": [{"productId": inactive_id, "quantity": 1}]}))
    cases.append(("missing_quantity", {**copy.deepcopy(base), "items": [{"productId": p1["id"]}]}))
    cases.append(("non_positive_product_id", {**copy.deepcopy(base), "items": [{"productId": -1, "quantity": 1}]}))

    for name, payload in cases:
        resp = post_order(api, payload)
        assert resp.status_code == 400, f"{name}: expected 400, got {resp.status_code}: {resp.text}"
        body = resp.json()
        assert body.get("error") == "validation_error", f"{name}: {body}"
        assert body.get("message"), f"{name}: missing message"

    malformed = requests.post(
        api.base_url + "/api/orders",
        data="{not-json",
        headers={"Content-Type": "application/json"},
        timeout=10,
    )
    assert malformed.status_code == 400, malformed.text
    assert malformed.json().get("error") == "validation_error"

    assert order_row_count(sql, api) == before_count, "rejected requests must not create orders"
    assert products_by_id(api)[p1["id"]]["stock"] == before_stock, "rejected requests must not change stock"
    # p2 也未被扣减
    _ = p2


def test_create_order_insufficient_stock_rolls_back(api, sql):
    products = [p for p in get_products(api) if p["stock"] >= 2]
    products.sort(key=lambda p: (-p["stock"], p["id"]))
    assert len(products) >= 2
    a = products[0]
    b_candidates = [p for p in products[1:] if 1 <= p["stock"] <= 98]
    assert b_candidates, f"need a product with stock 1..98, got {products}"
    b = b_candidates[0]
    qty_b = b["stock"] + 1
    assert 1 <= qty_b <= 99

    before_count = order_row_count(sql, api)
    before_products = products_by_id(api)
    payload = {
        "customerName": "库存回滚测试",
        "customerPhone": "13800001236",
        "items": [
            {"productId": a["id"], "quantity": 1},
            {"productId": b["id"], "quantity": qty_b},
        ],
    }
    resp = post_order(api, payload)
    assert resp.status_code == 409, f"expected 409, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert body.get("error") == "insufficient_stock", body
    assert body.get("message")

    after_count = order_row_count(sql, api)
    after_products = products_by_id(api)
    assert after_count == before_count, "failed order must not be persisted"
    assert after_products[a["id"]]["stock"] == before_products[a["id"]]["stock"], (
        "first item's stock decrement must be rolled back when a later item fails"
    )
    assert after_products[b["id"]]["stock"] == before_products[b["id"]]["stock"]


def test_create_order_repeatability_three_rounds(api):
    latencies_ms = []
    for i in range(3):
        (product,) = pick_products(api, min_stock=1, count=1)
        payload = {
            "customerName": f"重复测试{i}",
            "customerPhone": f"1380000{4000 + i}",
            "items": [{"productId": product["id"], "quantity": 1}],
        }
        started = time.perf_counter()
        resp = post_order(api, payload)
        elapsed = (time.perf_counter() - started) * 1000.0
        assert resp.status_code == 201, resp.text
        created = resp.json()
        assert created["totalCents"] == product["priceCents"]
        assert created["items"][0]["quantity"] == 1
        latencies_ms.append(elapsed)
    median_ms = statistics.median(latencies_ms)
    print(f"\nREPEATABILITY functional rounds_ms={[round(x, 2) for x in latencies_ms]} median_ms={round(median_ms, 2)}")
    assert median_ms < 3000.0, f"functional median latency too high: {median_ms}"


def test_create_order_concurrent_no_oversell(api, sql):
    products = [p for p in get_products(api) if p["stock"] >= 2]
    products.sort(key=lambda p: (-p["stock"], p["id"]))
    assert products
    product = products[0]
    stock_before = product["stock"]
    assert stock_before <= 99
    before_count = order_row_count(sql, api)

    def attempt(i):
        payload = {
            "customerName": f"并发买家{i}",
            "customerPhone": f"1380000{5000 + i}",
            "items": [{"productId": product["id"], "quantity": stock_before}],
        }
        return post_order(api, payload)

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(attempt, range(4)))

    statuses = sorted(r.status_code for r in results)
    assert statuses == [201, 409, 409, 409], (
        f"expected exactly one success and three stock conflicts, got "
        f"{[(r.status_code, r.text[:200]) for r in results]}"
    )
    for r in results:
        if r.status_code == 409:
            assert r.json().get("error") == "insufficient_stock", r.text
    created = [r.json() for r in results if r.status_code == 201][0]
    assert created["totalCents"] == product["priceCents"] * stock_before

    final_product = products_by_id(api)[product["id"]]
    assert final_product["stock"] == 0, f"stock must not go negative; got {final_product['stock']}"
    assert order_row_count(sql, api) == before_count + 1, "only one concurrent order may persist"


def test_performance_p95_and_error_rate(api):
    metrics = perf_check.run_perf(api.base_url)
    print("\nPERF_METRICS " + json.dumps(metrics, ensure_ascii=False))
    assert metrics["total_requests"] == perf_check.ROUNDS * perf_check.REQUESTS_PER_ROUND
    assert metrics["max_error_rate"] <= perf_check.MAX_ERROR_RATE, metrics
    assert metrics["total_errors"] == 0, metrics
    assert metrics["median_p95_ms"] <= perf_check.P95_THRESHOLD_MS, metrics
