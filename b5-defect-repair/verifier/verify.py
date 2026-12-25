#!/usr/bin/env python3
"""
B5 订单中心 · 黑盒 verifier（功能 / 回归 / 幂等 / 并发 / 性能 / UI 交互）。

设计约束：
- 只通过 HTTP 接口与浏览器交互断言最终行为，不读取 OrderService 等内部实现；
- 所有期望值都从接口实时读取（商品 id、初始库存、订单数量），不硬编码种子行 id 或库存；
- 每次运行前由 run.sh 起一个全新数据库（H2 内存库或全新 PostgreSQL 库），种子数据由 Flyway 初始化；
- 失败时打印 FAILED_CHECK=<case_id> 并退出码 1；全部通过打印 ALL_CHECKS_PASSED 并退出码 0。
"""

import argparse
import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor

P95_THRESHOLD_MS = float(os.environ.get("B5_P95_THRESHOLD_MS", "800"))
SLOW_FIRST_RESPONSE_S = 3.0
RECOVERY_DEADLINE_S = 2.7


class CheckFailure(Exception):
    pass


def require(cond, message):
    if not cond:
        raise CheckFailure(message)


def parse_json(raw):
    try:
        return json.loads(raw)
    except Exception:
        return {"_raw": raw[:500]}


def http_json(base, method, path, body=None, headers=None, timeout=20.0):
    url = base.rstrip("/") + path
    data = None
    hdrs = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return resp.status, parse_json(raw), elapsed_ms
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return e.code, parse_json(raw), elapsed_ms


class Api:
    def __init__(self, base):
        self.base = base

    def get(self, path, timeout=20.0):
        return http_json(self.base, "GET", path, timeout=timeout)

    def post(self, path, body, headers=None, timeout=20.0):
        return http_json(self.base, "POST", path, body, headers=headers, timeout=timeout)

    def products(self):
        status, body, _ = self.get("/api/products")
        require(status == 200, f"GET /api/products expected 200, got {status} {body}")
        items = body.get("items")
        require(isinstance(items, list) and items, f"GET /api/products returned no items: {body}")
        return items

    def product(self, pid):
        status, body, _ = self.get(f"/api/products/{pid}")
        require(status == 200, f"GET /api/products/{pid} expected 200, got {status} {body}")
        return body

    def orders(self, product_id=None):
        path = "/api/orders"
        if product_id is not None:
            path += f"?productId={product_id}"
        status, body, _ = self.get(path)
        require(status == 200, f"GET {path} expected 200, got {status} {body}")
        items = body.get("items")
        require(isinstance(items, list), f"GET {path} missing items list: {body}")
        return items

    def order_count(self, product_id):
        return len(self.orders(product_id))

    def by_sku(self, sku):
        for p in self.products():
            if p.get("sku") == sku:
                return p
        raise CheckFailure(f"seed product with sku {sku} not found")


# ---------------------------------------------------------------------------
# 功能与回归（F01 - F09）
# ---------------------------------------------------------------------------

def check_F01(api, ui_results):
    status, body, _ = api.get("/api/health")
    require(status == 200 and body.get("status") == "UP", f"health expected 200 UP, got {status} {body}")
    products = api.products()
    expected = {
        "SKU-BOOK-001": 12800,
        "SKU-KEYB-002": 45900,
        "SKU-LAMP-003": 8900,
        "SKU-CABLE-004": 2900,
    }
    by_sku = {p.get("sku"): p for p in products}
    stocks = []
    for sku, price in expected.items():
        require(sku in by_sku, f"missing seed sku {sku}; got {sorted(by_sku)}")
        p = by_sku[sku]
        require(p.get("priceCents") == price, f"{sku} priceCents {p.get('priceCents')} != {price}")
        require(isinstance(p.get("stock"), int) and p["stock"] >= 0, f"{sku} invalid stock {p.get('stock')}")
        require(isinstance(p.get("id"), int) and p["id"] > 0, f"{sku} invalid id {p.get('id')}")
        stocks.append(f"{sku}={p['stock']}")
    return f"health=UP; seed products ok: {', '.join(stocks)}"


def check_F02(api, ui_results):
    book = api.by_sku("SKU-BOOK-001")
    status, body, _ = api.get(f"/api/products/{book['id']}")
    require(status == 200, f"product detail expected 200, got {status}")
    for field in ("id", "sku", "name", "priceCents", "stock"):
        require(field in body, f"product detail missing {field}: {body}")
    require(body["id"] == book["id"] and body["sku"] == book["sku"], f"product detail mismatch: {body}")
    status2, body2, _ = api.get("/api/products/999999")
    require(status2 == 404 and body2.get("code") == "product_not_found",
            f"unknown product expected 404 product_not_found, got {status2} {body2}")
    return f"detail ok (id={book['id']}, sku={book['sku']}); unknown product -> 404 product_not_found"


def check_F03(api, ui_results):
    keyb = api.by_sku("SKU-KEYB-002")
    pid = keyb["id"]
    price = keyb["priceCents"]
    before = keyb["stock"]
    require(before >= 5, f"F03 needs stock >= 5 on {keyb['sku']}, got {before}")
    orders_before = api.order_count(pid)
    status, body, _ = api.post("/api/orders", {"productId": pid, "quantity": 2, "remark": "F03 正常下单"})
    require(status in (200, 201), f"create order expected 200/201, got {status} {body}")
    require(isinstance(body.get("orderId"), int) and body["orderId"] > 0, f"orderId invalid: {body}")
    require(isinstance(body.get("orderNo"), str) and body["orderNo"], f"orderNo missing: {body}")
    require(body.get("productId") == pid, f"productId mismatch: {body}")
    require(body.get("quantity") == 2, f"quantity mismatch: {body}")
    require(body.get("unitPriceCents") == price, f"unitPriceCents {body.get('unitPriceCents')} != {price}")
    require(body.get("amountCents") == price * 2, f"amountCents {body.get('amountCents')} != {price * 2}")
    require(body.get("stockAfter") == before - 2, f"stockAfter {body.get('stockAfter')} != {before - 2}")
    require(body.get("status") == "CREATED", f"status {body.get('status')} != CREATED")
    require(body.get("idempotentReplay", False) is False, f"idempotentReplay should be false: {body}")
    after = api.product(pid)["stock"]
    require(after == before - 2, f"product stock {after} != {before - 2}")
    orders = api.orders(pid)
    require(len(orders) == orders_before + 1, f"orders delta {len(orders) - orders_before} != 1")
    matched = [o for o in orders if o.get("orderId") == body["orderId"]]
    require(matched, f"created order {body['orderId']} not visible in GET /api/orders")
    require(matched[0].get("quantity") == 2 and matched[0].get("amountCents") == price * 2,
            f"order list row mismatch: {matched[0]}")
    return (f"orderId={body['orderId']} product={keyb['sku']} amountCents={body['amountCents']} "
            f"stock {before}->{after} stockAfter={body['stockAfter']} orders_delta=1")


def check_F04(api, ui_results):
    products = api.products()
    viable = [p for p in products if isinstance(p.get("stock"), int) and p["stock"] < 999]
    require(viable, "no product with stock < 999 for insufficient-stock check")
    p = min(viable, key=lambda x: x["stock"])
    pid = p["id"]
    before = p["stock"]
    qty = before + 10 if before + 10 <= 999 else before + 1
    orders_before = api.order_count(pid)
    status, body, _ = api.post("/api/orders", {"productId": pid, "quantity": qty, "remark": "F04 库存不足"})
    require(status == 409, f"expected 409 insufficient_stock, got {status} {body}")
    require(body.get("code") == "insufficient_stock", f"code {body.get('code')} != insufficient_stock")
    require(body.get("stockAfter") == before, f"stockAfter {body.get('stockAfter')} != {before}")
    after = api.product(pid)["stock"]
    require(after == before, f"stock changed on rejection: {before} -> {after}")
    require(api.order_count(pid) == orders_before, "order row created despite insufficient stock")
    return f"product={p['sku']} stock={before} qty={qty} -> 409 insufficient_stock, stockAfter={before}, orders_delta=0"


def check_F05(api, ui_results):
    keyb = api.by_sku("SKU-KEYB-002")
    pid = keyb["id"]
    before = keyb["stock"]
    orders_before = api.order_count(pid)
    cases = [
        ("qty=0", {"productId": pid, "quantity": 0, "remark": "F05 qty=0"}),
        ("qty=-3", {"productId": pid, "quantity": -3, "remark": "F05 qty=-3"}),
        ("qty=1000", {"productId": pid, "quantity": 1000, "remark": "F05 qty=1000"}),
        ("qty=missing", {"productId": pid, "remark": "F05 qty missing"}),
    ]
    for label, payload in cases:
        status, body, _ = api.post("/api/orders", payload)
        require(status == 400, f"{label}: expected 400, got {status} {body}")
        require(body.get("code") == "invalid_quantity", f"{label}: code {body.get('code')} != invalid_quantity")
        require(api.product(pid)["stock"] == before, f"{label}: stock changed from {before}")
        require(api.order_count(pid) == orders_before, f"{label}: order created for invalid quantity")
    return f"{', '.join(label for label, _ in cases)} -> all 400 invalid_quantity; stock stayed {before}; orders_delta=0"


def check_F06(api, ui_results):
    book = api.by_sku("SKU-BOOK-001")
    pid = book["id"]
    before = book["stock"]
    orders_before = api.order_count(pid)
    remark_200 = "备" * 200
    status, body, _ = api.post("/api/orders", {"productId": pid, "quantity": 1, "remark": remark_200})
    require(status in (200, 201), f"remark len=200 expected 200/201 (closed right boundary), got {status} {body}")
    require(body.get("stockAfter") == before - 1, f"remark len=200: stockAfter {body.get('stockAfter')} != {before - 1}")
    stock_after_ok = api.product(pid)["stock"]
    orders_after_ok = api.order_count(pid)
    require(stock_after_ok == before - 1, f"remark len=200: stock {before} -> {stock_after_ok}")
    require(orders_after_ok == orders_before + 1, f"remark len=200: orders delta {orders_after_ok - orders_before} != 1")

    remark_201 = "备" * 201
    status2, body2, _ = api.post("/api/orders", {"productId": pid, "quantity": 1, "remark": remark_201})
    require(status2 == 400, f"remark len=201 expected 400, got {status2} {body2}")
    require(body2.get("code") == "invalid_remark", f"remark len=201: code {body2.get('code')} != invalid_remark")
    stock_final = api.product(pid)["stock"]
    orders_final = api.order_count(pid)
    require(stock_final == stock_after_ok, f"remark len=201 leaked stock: {stock_after_ok} -> {stock_final} (transaction rollback failed)")
    require(orders_final == orders_after_ok, f"remark len=201 leaked order: {orders_after_ok} -> {orders_final}")
    return (f"len=200 -> 201 accepted, stock {before}->{stock_after_ok}; len=201 -> 400 invalid_remark, "
            f"stock stayed {stock_final}, orders stayed {orders_final}")


def check_F07(api, ui_results):
    keyb = api.by_sku("SKU-KEYB-002")
    pid = keyb["id"]
    before = keyb["stock"]
    orders_before = api.order_count(pid)
    key = f"F07-{uuid.uuid4()}"
    payload = {"productId": pid, "quantity": 1, "remark": "F07 幂等重放"}
    status1, body1, _ = api.post("/api/orders", payload, headers={"Idempotency-Key": key})
    require(status1 in (200, 201), f"first create expected 200/201, got {status1} {body1}")
    require(body1.get("idempotentReplay", False) is False, f"first create idempotentReplay should be false: {body1}")
    require(body1.get("stockAfter") == before - 1, f"first create stockAfter {body1.get('stockAfter')} != {before - 1}")
    order_id = body1.get("orderId")
    require(isinstance(order_id, int) and order_id > 0, f"first create orderId invalid: {body1}")
    mid_stock = api.product(pid)["stock"]
    require(mid_stock == before - 1, f"stock after first create {mid_stock} != {before - 1}")

    status2, body2, _ = api.post("/api/orders", payload, headers={"Idempotency-Key": key})
    require(status2 in (200, 201), f"replay expected 200/201, got {status2} {body2}")
    require(body2.get("orderId") == order_id, f"replay orderId {body2.get('orderId')} != {order_id}")
    require(body2.get("idempotentReplay") is True, f"replay idempotentReplay should be true: {body2}")
    require(body2.get("stockAfter") == before - 1, f"replay stockAfter {body2.get('stockAfter')} != {before - 1}")
    require(body2.get("amountCents") == body1.get("amountCents"), "replay amountCents differs from original")
    final_stock = api.product(pid)["stock"]
    require(final_stock == before - 1, f"replay deducted stock again: {before} -> {final_stock}")
    final_orders = api.order_count(pid)
    require(final_orders == orders_before + 1, f"replay created extra order: delta={final_orders - orders_before}")
    return (f"key={key[:14]}... orderId={order_id} replay=true; stock {before}->{final_stock}; "
            f"orders_delta={final_orders - orders_before}")


def check_F08(api, ui_results):
    keyb = api.by_sku("SKU-KEYB-002")
    pid = keyb["id"]
    key = f"F08-{uuid.uuid4()}"
    payload = {"productId": pid, "quantity": 1, "remark": "F08 冲突基线"}
    status1, body1, _ = api.post("/api/orders", payload, headers={"Idempotency-Key": key})
    require(status1 in (200, 201), f"baseline create expected 200/201, got {status1} {body1}")
    stock_mid = api.product(pid)["stock"]
    orders_mid = api.order_count(pid)

    conflict_payload = {"productId": pid, "quantity": 2, "remark": "F08 冲突基线"}
    status2, body2, _ = api.post("/api/orders", conflict_payload, headers={"Idempotency-Key": key})
    require(status2 == 409, f"conflicting payload expected 409, got {status2} {body2}")
    require(body2.get("code") == "idempotency_conflict", f"code {body2.get('code')} != idempotency_conflict")
    require(api.product(pid)["stock"] == stock_mid, "conflicting replay changed stock")
    require(api.order_count(pid) == orders_mid, "conflicting replay created an order")
    return f"same key + different quantity -> 409 idempotency_conflict; stock stayed {stock_mid}; orders stayed {orders_mid}"


def check_F09(api, ui_results):
    status, body, _ = api.post("/api/orders", {"productId": 999999, "quantity": 1, "remark": "F09 不存在商品"})
    require(status == 404, f"unknown product order expected 404, got {status} {body}")
    require(body.get("code") == "product_not_found", f"code {body.get('code')} != product_not_found")
    return "unknown productId=999999 -> 404 product_not_found"


# ---------------------------------------------------------------------------
# UI 交互（U01 - U04，由 ui_checks.py 在 Chromium 中执行）
# ---------------------------------------------------------------------------

UI_IDS = [
    "U01_ui_success_shows_authoritative_stock",
    "U02_ui_insufficient_keeps_stock_and_shows_error",
    "U03_ui_double_submit_coalesced",
    "U04_ui_slow_response_retry_is_idempotent",
]


def ui_check_case(uid):
    def _inner(api, ui_results):
        if ui_results is None:
            raise CheckFailure("UI check results unavailable (ui_checks.py did not produce JSON)")
        item = ui_results.get(uid)
        if item is None:
            raise CheckFailure(f"UI check {uid} not reported")
        if not item.get("ok"):
            raise CheckFailure(item.get("detail", "UI check failed"))
        return item.get("detail", "")
    return _inner


# ---------------------------------------------------------------------------
# 并发（C01 - C02）
# ---------------------------------------------------------------------------

def run_concurrent(api_base, requests_spec, workers):
    """requests_spec: list of (path, body, headers). 返回 [(status, body, ms)]。"""
    start = threading.Event()

    def one(spec):
        path, body, headers = spec
        start.wait()
        return http_json(api_base, "POST", path, body, headers=headers, timeout=30.0)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(one, spec) for spec in requests_spec]
        time.sleep(0.25)
        start.set()
        return [f.result() for f in futures]


def check_C01(api, ui_results):
    products = api.products()
    p = max(products, key=lambda x: x.get("stock", -1))
    pid = p["id"]
    initial = p["stock"]
    require(initial >= 10, f"C01 needs a product with stock >= 10, best is {p['sku']} stock={initial}")
    total = 2 * initial + 20
    workers = min(120, total)
    orders_before = api.order_count(pid)
    specs = [("/api/orders", {"productId": pid, "quantity": 1, "remark": "C01 并发扣减"}, None) for _ in range(total)]
    results = run_concurrent(api.base, specs, workers)
    successes = [r for r in results if r[0] in (200, 201)]
    conflicts = [r for r in results if r[0] == 409]
    other = [r for r in results if r[0] not in (200, 201, 409)]
    require(not other, f"unexpected HTTP statuses under concurrency: {sorted(set(r[0] for r in other))}")
    bad_conflict = [r for r in conflicts if r[1].get("code") != "insufficient_stock"]
    require(not bad_conflict, f"409 without insufficient_stock code: {bad_conflict[:1]}")
    stock_after = api.product(pid)["stock"]
    orders_delta = api.order_count(pid) - orders_before
    require(len(successes) == initial,
            f"NO_OVERSELL violated: initial_stock={initial}, requests={total}, success={len(successes)}")
    require(len(conflicts) == total - initial, f"conflicts={len(conflicts)} != {total - initial}")
    require(stock_after == 0, f"final stock {stock_after} != 0")
    require(orders_delta == initial, f"orders delta {orders_delta} != {initial}")
    return (f"product={p['sku']} initial_stock={initial} requests={total} workers={workers} "
            f"success={len(successes)} conflict=409x{len(conflicts)} stock_after={stock_after} orders_delta={orders_delta}")


def check_C02(api, ui_results):
    products = api.products()
    p = max(products, key=lambda x: x.get("stock", -1))
    pid = p["id"]
    initial = p["stock"]
    require(initial >= 1, f"C02 needs a product with remaining stock >= 1, best is {p['sku']} stock={initial}")
    key = f"C02-{uuid.uuid4()}"
    payload = {"productId": pid, "quantity": 1, "remark": "C02 并发同幂等键"}
    total = 12
    orders_before = api.order_count(pid)
    specs = [("/api/orders", payload, {"Idempotency-Key": key}) for _ in range(total)]
    results = run_concurrent(api.base, specs, total)
    statuses = [r[0] for r in results]
    require(all(s in (200, 201) for s in statuses),
            f"same-key concurrent requests returned unexpected statuses: {sorted(set(statuses))}")
    order_ids = {r[1].get("orderId") for r in results}
    require(len(order_ids) == 1 and None not in order_ids, f"same key produced multiple orderIds: {order_ids}")
    created = [r for r in results if r[1].get("idempotentReplay") is False]
    replays = [r for r in results if r[1].get("idempotentReplay") is True]
    require(len(created) == 1, f"expected exactly 1 created response (idempotentReplay=false), got {len(created)}")
    require(len(replays) == total - 1, f"expected {total - 1} replay responses, got {len(replays)}")
    stock_after = api.product(pid)["stock"]
    orders_delta = api.order_count(pid) - orders_before
    require(stock_after == initial - 1, f"stock {initial} -> {stock_after}, expected {initial - 1}")
    require(orders_delta == 1, f"orders delta {orders_delta} != 1")
    return (f"product={p['sku']} key={key[:14]}... requests={total} orderId={next(iter(order_ids))} "
            f"created=1 replay={len(replays)} stock {initial}->{stock_after} orders_delta=1")


# ---------------------------------------------------------------------------
# 性能（P01）
# ---------------------------------------------------------------------------

def check_P01(api, ui_results):
    products = api.products()
    p = max(products, key=lambda x: x.get("stock", -1))
    pid = p["id"]
    total = 200
    concurrency = 10
    specs = [("/api/orders", {"productId": pid, "quantity": 1, "remark": "P01 性能采样"}, None) for _ in range(total)]
    results = run_concurrent(api.base, specs, concurrency)
    latencies = sorted(r[2] for r in results)
    p50 = latencies[total // 2 - 1]
    p95 = latencies[189]  # 200 个请求升序第 190 位（1-indexed）
    max_ms = latencies[-1]
    expected_codes = {"insufficient_stock"}
    unexpected = 0
    counts = {"ok": 0, "conflict": 0}
    for status, body, _ in results:
        if status in (200, 201):
            counts["ok"] += 1
        elif status == 409 and body.get("code") in expected_codes:
            counts["conflict"] += 1
        else:
            unexpected += 1
    error_rate = unexpected / float(total)
    require(error_rate == 0.0, f"error_rate={error_rate:.3f} ({unexpected}/{total} unexpected responses)")
    require(p95 <= P95_THRESHOLD_MS,
            f"P95 {p95:.1f}ms exceeds threshold {P95_THRESHOLD_MS:.0f}ms (p50={p50:.1f}ms max={max_ms:.1f}ms)")
    return (f"requests={total} concurrency={concurrency} ok={counts['ok']} conflict={counts['conflict']} "
            f"error_rate={error_rate:.3f} p50={p50:.1f}ms p95={p95:.1f}ms max={max_ms:.1f}ms "
            f"(threshold p95<={P95_THRESHOLD_MS:.0f}ms)")


CHECKS = [
    ("F01_seed_products_and_health", check_F01),
    ("F02_product_detail_and_not_found", check_F02),
    ("F03_create_order_success_contract", check_F03),
    ("F04_insufficient_stock_conflict", check_F04),
    ("F05_invalid_quantity_rejected", check_F05),
    ("F06_remark_boundary_and_atomicity", check_F06),
    ("F07_idempotency_replay_same_key", check_F07),
    ("F08_idempotency_conflict_different_payload", check_F08),
    ("F09_order_product_not_found_404", check_F09),
    ("U01_ui_success_shows_authoritative_stock", ui_check_case(UI_IDS[0])),
    ("U02_ui_insufficient_keeps_stock_and_shows_error", ui_check_case(UI_IDS[1])),
    ("U03_ui_double_submit_coalesced", ui_check_case(UI_IDS[2])),
    ("U04_ui_slow_response_retry_is_idempotent", ui_check_case(UI_IDS[3])),
    ("C01_concurrent_no_oversell", check_C01),
    ("C02_concurrent_same_idempotency_key", check_C02),
    ("P01_perf_p95_and_error_rate", check_P01),
]


def run_ui_checks(frontend_url, api_url, timeout_s=180):
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui_checks.py")
    if not os.path.exists(script):
        return None, f"ui_checks.py not found at {script}"
    cmd = [sys.executable, script, "--frontend-url", frontend_url, "--api-url", api_url]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s)
    except subprocess.TimeoutExpired:
        return None, f"ui_checks.py timed out after {timeout_s}s"
    if proc.returncode != 0:
        return None, f"ui_checks.py exit={proc.returncode}: {(proc.stderr or proc.stdout)[-800:]}"
    try:
        data = json.loads(proc.stdout.strip().splitlines()[-1])
    except Exception as e:
        return None, f"cannot parse ui_checks.py output ({e}): {proc.stdout[-500:]}"
    items = {item["id"]: item for item in data.get("results", [])}
    return items, None


def main():
    parser = argparse.ArgumentParser(description="B5 order verifier")
    parser.add_argument("--api-url", default=os.environ.get("B5_API_URL", "http://127.0.0.1:8080"))
    parser.add_argument("--frontend-url", default=os.environ.get("B5_FRONTEND_URL", "http://127.0.0.1:5173"))
    parser.add_argument("--no-ui", action="store_true", help="skip browser UI checks (debug only; not a pass)")
    parser.add_argument("--only", default="", help="comma-separated check id prefixes for debugging")
    args = parser.parse_args()

    api = Api(args.api_url)
    ui_results = None
    ui_error = None

    only = [x.strip() for x in args.only.split(",") if x.strip()]
    failed = []
    total = 0
    ui_loaded = False
    for cid, fn in CHECKS:
        if only and not any(cid.startswith(prefix) for prefix in only):
            continue
        total += 1
        try:
            if cid.startswith("U"):
                if not ui_loaded:
                    ui_loaded = True
                    if args.no_ui:
                        ui_results = {uid: {"id": uid, "ok": False, "detail": "UI checks disabled by --no-ui"} for uid in UI_IDS}
                    else:
                        ui_results, ui_error = run_ui_checks(args.frontend_url, args.api_url)
                        if ui_results is None:
                            print(f"UI_CHECKS_SETUP_FAILED | {ui_error}", flush=True)
                            ui_results = {uid: {"id": uid, "ok": False, "detail": f"ui setup failed: {ui_error}"} for uid in UI_IDS}
                detail = fn(api, ui_results)
            else:
                detail = fn(api, None)
            print(f"PASS {cid} | {detail}", flush=True)
        except CheckFailure as e:
            failed.append(cid)
            print(f"FAIL {cid} | {e}", flush=True)
        except Exception as e:
            failed.append(cid)
            print(f"FAIL {cid} | unexpected {type(e).__name__}: {e}", flush=True)

    print(f"CHECKS_TOTAL={total} PASSED={total - len(failed)} FAILED={len(failed)}", flush=True)
    if failed:
        for cid in failed:
            print(f"FAILED_CHECK={cid}", flush=True)
        return 1
    print("ALL_CHECKS_PASSED", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
