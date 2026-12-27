"""测试通用 HTTP / UI 辅助（不依赖被测项目内部代码）。"""
from __future__ import annotations

import time
from datetime import datetime, timedelta

from harness import Workbench, http_json


def parse_dt(value: str) -> datetime:
    return datetime.fromisoformat(value)


def get_member(bench: Workbench, member_id: int) -> dict:
    status, body = http_json("GET", f"{bench.api_url}/api/members/{member_id}")
    assert status == 200, f"GET member {member_id} -> {status} {body}"
    assert isinstance(body, dict)
    return body


def get_history(bench: Workbench, member_id: int) -> dict:
    status, body = http_json("GET", f"{bench.api_url}/api/members/{member_id}/renewals")
    assert status == 200, f"GET history {member_id} -> {status} {body}"
    assert isinstance(body, dict)
    return body


def post_renewal(
    bench: Workbench,
    member_id: int | None,
    amount_cents: int | None,
    expected_version: int | None = None,
    timeout: float = 20.0,
):
    payload: dict = {}
    if member_id is not None:
        payload["memberId"] = member_id
    if amount_cents is not None:
        payload["amountCents"] = amount_cents
    if expected_version is not None:
        payload["expectedVersion"] = expected_version
    return http_json("POST", f"{bench.api_url}/api/renewals", payload, timeout=timeout)


def expected_expiry_after(expires_at: str, days: int, count: int = 1) -> datetime:
    return parse_dt(expires_at) + timedelta(days=days * count)


def wait_message(page, kind: str | None = None, contains: str | None = None, timeout: float = 8.0):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        locator = page.locator('[data-testid="message"]')
        if locator.count() > 0:
            text = locator.inner_text()
            current_kind = locator.get_attribute("data-kind")
            last = (current_kind, text)
            if (kind is None or current_kind == kind) and (contains is None or contains in text):
                return current_kind, text
        time.sleep(0.05)
    raise AssertionError(f"message wait failed: {last}")


def wait_text(page, selector: str, contains: str, timeout: float = 8.0) -> str:
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        locator = page.locator(selector)
        if locator.count() > 0:
            text = locator.inner_text()
            last = text
            if contains in text:
                return text
        time.sleep(0.05)
    raise AssertionError(f"text wait failed for {selector}: last={last!r} expected contains {contains!r}")


def wait_history_count(page, expected: int, timeout: float = 8.0) -> int:
    deadline = time.time() + timeout
    last = -1
    while time.time() < deadline:
        count = page.locator('[data-testid="history-item"]').count()
        last = count
        if count == expected:
            return count
        time.sleep(0.05)
    raise AssertionError(f"history count wait failed: last={last}, expected={expected}")


def load_member_page(page, frontend_url: str, member_id: int, expected_name_part: str):
    page.goto(frontend_url, wait_until="domcontentloaded")
    page.wait_for_selector('[data-testid="member-info"]', timeout=10000)
    page.fill('[data-testid="member-id"]', str(member_id))
    page.click('[data-testid="load-member"]')
    page.wait_for_function(
        "(part) => (document.querySelector('[data-testid=\"member-name\"]')?.textContent || '').includes(part)",
        arg=expected_name_part,
        timeout=10000,
    )
