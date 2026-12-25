#!/usr/bin/env python3
"""
B5 订单中心 · 浏览器交互黑盒检查（Chromium via Playwright）。

只依赖任务说明里约定的 data-testid 选择器与 HTTP 接口，不引用任何前端源码模块。
输出最后一行 JSON：{"results": [{"id": ..., "ok": true/false, "detail": ...}, ...]}
"""

import argparse
import asyncio
import json
import time
import urllib.error
import urllib.request

SLOW_FIRST_RESPONSE_S = 3.0
RECOVERY_DEADLINE_S = 2.7

UI_IDS = [
    "U01_ui_success_shows_authoritative_stock",
    "U02_ui_insufficient_keeps_stock_and_shows_error",
    "U03_ui_double_submit_coalesced",
    "U04_ui_slow_response_retry_is_idempotent",
]


def http_json(api_url, method, path, body=None, timeout=15.0):
    url = api_url.rstrip("/") + path
    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, {"_raw": raw[:300]}


def get_products(api_url):
    status, body = http_json(api_url, "GET", "/api/products")
    if status != 200:
        raise AssertionError(f"GET /api/products -> {status} {body}")
    items = body.get("items", [])
    if not items:
        raise AssertionError("GET /api/products returned no items")
    return items


def get_product(api_url, pid):
    status, body = http_json(api_url, "GET", f"/api/products/{pid}")
    if status != 200:
        raise AssertionError(f"GET /api/products/{pid} -> {status} {body}")
    return body


def order_count(api_url, pid):
    status, body = http_json(api_url, "GET", f"/api/orders?productId={pid}")
    if status != 200:
        raise AssertionError(f"GET /api/orders?productId={pid} -> {status} {body}")
    return len(body.get("items", []))


async def open_app(page, frontend_url):
    await page.goto(frontend_url.rstrip("/") + "/", wait_until="domcontentloaded")
    await page.wait_for_selector('[data-testid^="stock-"]', timeout=10000)


async def select_product(page, pid):
    await page.click(f'[data-testid="select-{pid}"]')
    await page.wait_for_selector('[data-testid="order-panel"]', timeout=5000)


async def fill_qty(page, qty):
    await page.fill('[data-testid="qty-input"]', str(qty))


async def message_state(page):
    loc = page.locator('[data-testid="order-message"]')
    kind = await loc.get_attribute("data-kind")
    text = (await loc.inner_text()).strip()
    return kind, text


async def wait_kind(page, expected, timeout):
    js = (
        "(k) => { const el = document.querySelector('[data-testid=\"order-message\"]');"
        " return !!el && el.getAttribute('data-kind') === k; }"
    )
    try:
        await page.wait_for_function(js, arg=expected, timeout=int(timeout * 1000))
    except Exception:
        kind, text = await message_state(page)
        raise AssertionError(
            f"expected order-message data-kind='{expected}' within {timeout}s, "
            f"actual kind='{kind}' text='{text[:100]}'"
        )


async def displayed_stock(page, pid):
    txt = (await page.locator(f'[data-testid="stock-{pid}"]').inner_text()).strip()
    return int(txt)


async def wait_displayed_stock(page, pid, expected, timeout=6.0):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        try:
            last = await displayed_stock(page, pid)
            if last == expected:
                return last
        except Exception as e:
            last = type(e).__name__
        await asyncio.sleep(0.05)
    raise AssertionError(
        f"displayed stock[{pid}] did not become {expected} within {timeout}s (last={last})"
    )


async def u01(page, frontend_url, api_url):
    products = get_products(api_url)
    p = max(products, key=lambda x: x.get("stock", -1))
    before = p["stock"]
    if before < 3:
        raise AssertionError(f"not enough stock for U01: {p['sku']} stock={before}")
    orders_before = order_count(api_url, p["id"])
    await open_app(page, frontend_url)
    await select_product(page, p["id"])
    await fill_qty(page, 1)
    await page.click('[data-testid="submit-btn"]')
    await wait_kind(page, "success", 6.0)
    shown = await wait_displayed_stock(page, p["id"], before - 1, 4.0)
    server = get_product(api_url, p["id"])["stock"]
    delta = order_count(api_url, p["id"]) - orders_before
    if server != before - 1:
        raise AssertionError(f"server stock {before} -> {server}, expected {before - 1}")
    if delta != 1:
        raise AssertionError(f"orders delta {delta} != 1")
    if shown != server:
        raise AssertionError(f"displayed stock {shown} != server stock {server}")
    return (
        f"product={p['sku']} stock {before}->{server}, displayed={shown}, "
        f"orders_delta={delta}, message_kind=success"
    )


async def u02(page, frontend_url, api_url):
    products = get_products(api_url)
    p = min(products, key=lambda x: x.get("stock", 10**9))
    before = p["stock"]
    qty = before + 10 if before + 10 <= 999 else before + 1
    orders_before = order_count(api_url, p["id"])
    await open_app(page, frontend_url)
    await select_product(page, p["id"])
    await fill_qty(page, qty)
    await page.click('[data-testid="submit-btn"]')
    await wait_kind(page, "error", 5.0)
    await wait_displayed_stock(page, p["id"], before, 5.0)
    await asyncio.sleep(0.3)
    shown = await displayed_stock(page, p["id"])
    kind, text = await message_state(page)
    server = get_product(api_url, p["id"])["stock"]
    delta = order_count(api_url, p["id"]) - orders_before
    if shown != before:
        raise AssertionError(f"displayed stock {shown} != {before} after rejected order")
    if server != before:
        raise AssertionError(f"server stock changed on rejection: {before} -> {server}")
    if delta != 0:
        raise AssertionError(f"order created despite insufficient stock: delta={delta}")
    if not text:
        raise AssertionError("order-message is empty on failure")
    return (
        f"product={p['sku']} qty={qty} (stock={before}) -> message_kind={kind} "
        f"text='{text[:40]}', displayed={shown}, server_stock={server}, orders_delta=0"
    )


async def u03(page, frontend_url, api_url):
    products = get_products(api_url)
    p = max(products, key=lambda x: x.get("stock", -1))
    before = p["stock"]
    if before < 3:
        raise AssertionError(f"not enough stock for U03: {p['sku']} stock={before}")
    orders_before = order_count(api_url, p["id"])
    attempts = {"count": 0}

    async def handler(route):
        if route.request.method != "POST":
            await route.continue_()
            return
        attempts["count"] += 1
        await asyncio.sleep(0.7)
        await route.continue_()

    await page.route("**/api/orders", handler)
    await open_app(page, frontend_url)
    await select_product(page, p["id"])
    await fill_qty(page, 1)
    submit = page.locator('[data-testid="submit-btn"]')
    await submit.click()
    await asyncio.sleep(0.05)  # 同一次提交在途时再点一次（真实用户双击场景）
    await submit.evaluate("(el) => { el.click() }")
    await wait_kind(page, "success", 8.0)
    await wait_displayed_stock(page, p["id"], before - 1, 5.0)
    await asyncio.sleep(1.6)  # 等在途请求全部返回
    shown = await displayed_stock(page, p["id"])
    server = get_product(api_url, p["id"])["stock"]
    delta = order_count(api_url, p["id"]) - orders_before
    if attempts["count"] != 1 or delta != 1 or server != before - 1 or shown != before - 1:
        raise AssertionError(
            f"double submit not coalesced: post_requests={attempts['count']} orders_delta={delta} "
            f"server_stock={server} displayed={shown} expected stock {before}->{before - 1}"
        )
    return (
        f"dbl click -> post_requests=1, orders_delta=1, stock {before}->{server}, displayed={shown}"
    )


async def u04(page, frontend_url, api_url):
    products = get_products(api_url)
    p = max(products, key=lambda x: x.get("stock", -1))
    before = p["stock"]
    if before < 3:
        raise AssertionError(f"not enough stock for U04: {p['sku']} stock={before}")
    orders_before = order_count(api_url, p["id"])
    attempts = {"count": 0}

    async def handler(route):
        if route.request.method != "POST":
            await route.continue_()
            return
        attempts["count"] += 1
        n = attempts["count"]
        if n == 1:
            # 第一个请求真实抵达后端并生成订单，但响应被延迟 3.0s 才返回（模拟慢响应/超时）
            try:
                resp = await route.fetch()
            except Exception:
                await route.continue_()
                return

            async def delayed():
                await asyncio.sleep(SLOW_FIRST_RESPONSE_S)
                try:
                    await route.fulfill(response=resp)
                except Exception:
                    pass

            asyncio.create_task(delayed())
            return
        await route.continue_()

    await page.route("**/api/orders", handler)
    await open_app(page, frontend_url)
    await select_product(page, p["id"])
    await fill_qty(page, 1)
    t0 = time.monotonic()
    await page.click('[data-testid="submit-btn"]')
    await wait_kind(page, "success", 7.0)
    elapsed = time.monotonic() - t0
    await wait_displayed_stock(page, p["id"], before - 1, 5.0)
    await asyncio.sleep(0.6)
    shown = await displayed_stock(page, p["id"])
    kind, text = await message_state(page)
    server = get_product(api_url, p["id"])["stock"]
    delta = order_count(api_url, p["id"]) - orders_before
    if elapsed > RECOVERY_DEADLINE_S:
        raise AssertionError(
            f"slow first response not recovered within {RECOVERY_DEADLINE_S}s "
            f"(timeout must be <=2s + retry): elapsed={elapsed:.2f}s "
            f"post_requests={attempts['count']} message='{text[:60]}'"
        )
    if attempts["count"] < 2:
        raise AssertionError(
            f"no retry observed after slow first response: post_requests={attempts['count']} "
            f"elapsed={elapsed:.2f}s"
        )
    if delta != 1 or server != before - 1 or shown != before - 1 or kind != "success":
        raise AssertionError(
            f"retry not idempotent: orders_delta={delta} server_stock={server} displayed={shown} "
            f"kind={kind} expected stock {before}->{before - 1} orders_delta=1"
        )
    return (
        f"first response delayed {SLOW_FIRST_RESPONSE_S}s; recovered in {elapsed:.2f}s, "
        f"post_requests={attempts['count']}, orders_delta=1, stock {before}->{server}"
    )


async def run_all(args):
    try:
        from playwright.async_api import async_playwright
    except Exception as e:
        msg = f"playwright not available: {type(e).__name__}: {e}"
        return [{"id": uid, "ok": False, "detail": msg} for uid in UI_IDS]

    checks = [u01, u02, u03, u04]
    results = []
    async with async_playwright() as p:
        try:
            browser = await p.chromium.launch()
        except Exception as e:
            msg = f"chromium launch failed: {type(e).__name__}: {str(e)[:300]}"
            return [{"id": uid, "ok": False, "detail": msg} for uid in UI_IDS]
        for uid, fn in zip(UI_IDS, checks):
            ctx = None
            try:
                ctx = await browser.new_context(viewport={"width": 1280, "height": 900})
                page = await ctx.new_page()
                page.set_default_timeout(8000)
                detail = await fn(page, args.frontend_url, args.api_url)
                results.append({"id": uid, "ok": True, "detail": detail})
            except Exception as e:
                msg = str(e) or type(e).__name__
                results.append({"id": uid, "ok": False, "detail": f"{type(e).__name__}: {msg}"[:600]})
            finally:
                if ctx is not None:
                    try:
                        await ctx.close()
                    except Exception:
                        pass
        try:
            await browser.close()
        except Exception:
            pass
    return results


def main():
    parser = argparse.ArgumentParser(description="B5 UI checks (Playwright)")
    parser.add_argument("--frontend-url", default="http://127.0.0.1:5173")
    parser.add_argument("--api-url", default="http://127.0.0.1:8080")
    args = parser.parse_args()
    try:
        results = asyncio.run(run_all(args))
    except Exception as e:
        results = [{"id": uid, "ok": False, "detail": f"ui_checks crashed: {type(e).__name__}: {e}"} for uid in UI_IDS]
    print(json.dumps({"results": results}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
