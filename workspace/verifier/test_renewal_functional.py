"""功能与页面回归：API 契约、校验、事务原子性、页面交互与 409 错误映射。"""
from __future__ import annotations

import time

from helpers import (
    expected_expiry_after,
    get_history,
    get_member,
    load_member_page,
    parse_dt,
    post_renewal,
    wait_history_count,
    wait_message,
    wait_text,
)
from harness import Workbench, http_json


def test_seed_data_and_health(workbench: Workbench):
    status, body = http_json("GET", f"{workbench.api_url}/api/health")
    assert status == 200 and body["status"] == "UP"
    assert body["service"] == "b5-renewal-backend"

    assert get_member(workbench, 1)["name"] == "林晓舟（虚构）"
    assert get_member(workbench, 2)["name"] == "周明远（虚构）"
    frozen = get_member(workbench, 3)
    assert frozen["name"] == "陈静怡（虚构）"
    assert frozen["status"] == "FROZEN"


def test_renewal_success_contract_and_persistence(workbench: Workbench):
    before = get_member(workbench, 2)
    history_before = get_history(workbench, 2)

    status, body = post_renewal(workbench, 2, 9900, expected_version=before["version"])
    assert status == 200, body
    assert body["orderNo"].startswith("RN-")
    assert body["memberId"] == 2
    assert body["amountCents"] == 9900
    assert body["status"] == "PAID"
    assert body["memberVersion"] == before["version"] + 1
    assert parse_dt(body["expiresAtBefore"]) == parse_dt(before["expiresAt"])
    assert parse_dt(body["expiresAtAfter"]) == expected_expiry_after(
        before["expiresAt"], workbench.cfg.renewal_days
    )

    after = get_member(workbench, 2)
    assert after["expiresAt"] == body["expiresAtAfter"]
    assert after["version"] == before["version"] + 1
    assert after["orderCount"] == before["orderCount"] + 1
    assert after["renewalCount"] == before["renewalCount"] + 1

    history_after = get_history(workbench, 2)
    assert history_after["total"] == history_before["total"] + 1
    last_order = history_after["orders"][-1]
    assert last_order["orderNo"] == body["orderNo"]
    assert last_order["amountCents"] == 9900
    assert last_order["expiresAtBefore"] == body["expiresAtBefore"]
    assert last_order["expiresAtAfter"] == body["expiresAtAfter"]


def test_member_not_found_returns_404(workbench: Workbench):
    status, body = post_renewal(workbench, 999999, 9900)
    assert status == 404 and body["code"] == "MEMBER_NOT_FOUND", (status, body)

    status, body = http_json("GET", f"{workbench.api_url}/api/members/999999")
    assert status == 404 and body["code"] == "MEMBER_NOT_FOUND", (status, body)
    status, body = http_json("GET", f"{workbench.api_url}/api/members/999999/renewals")
    assert status == 404 and body["code"] == "MEMBER_NOT_FOUND", (status, body)


def test_zero_and_negative_amount_rejected_422(workbench: Workbench):
    before = get_member(workbench, 2)
    history_before = get_history(workbench, 2)["total"]

    for amount in (0, -1, -9900):
        status, body = post_renewal(workbench, 2, amount)
        assert status == 422 and body["code"] == "INVALID_AMOUNT", (amount, status, body)

    status, body = http_json("POST", f"{workbench.api_url}/api/renewals", {"memberId": 2})
    assert status == 422 and body["code"] == "INVALID_AMOUNT", (status, body)

    after = get_member(workbench, 2)
    assert after["expiresAt"] == before["expiresAt"]
    assert after["version"] == before["version"]
    assert get_history(workbench, 2)["total"] == history_before


def test_inactive_member_rejected_atomically(workbench: Workbench):
    before = get_member(workbench, 3)
    history_before = get_history(workbench, 3)["total"]

    status, body = post_renewal(workbench, 3, 9900)
    assert status == 422 and body["code"] == "MEMBER_INACTIVE", (status, body)

    after = get_member(workbench, 3)
    assert after["expiresAt"] == before["expiresAt"]
    assert after["version"] == before["version"]
    assert after["orderCount"] == before["orderCount"]
    assert after["renewalCount"] == before["renewalCount"]
    assert get_history(workbench, 3)["total"] == history_before


def test_stale_expected_version_returns_409_without_writes(workbench: Workbench):
    before = get_member(workbench, 1)
    history_before = get_history(workbench, 1)["total"]

    status, body = post_renewal(workbench, 1, 9900, expected_version=before["version"] + 100)
    assert status == 409 and body["code"] == "RENEWAL_CONFLICT", (status, body)
    assert body.get("details", {}).get("currentVersion") == before["version"]

    after = get_member(workbench, 1)
    assert after["expiresAt"] == before["expiresAt"]
    assert after["version"] == before["version"]
    assert get_history(workbench, 1)["total"] == history_before


def test_page_load_and_successful_renewal_updates_view(page, workbench: Workbench):
    before = get_member(workbench, 2)
    history_before = get_history(workbench, 2)["total"]

    load_member_page(page, workbench.frontend_url, 2, "周明远")
    assert page.locator('[data-testid="member-expires"]').inner_text() == before["expiresAt"]

    page.fill('[data-testid="amount-cents"]', "9900")
    page.click('[data-testid="renew-button"]')
    kind, text = wait_message(page, kind="success", contains="续费成功", timeout=4.0)
    assert kind == "success" and "RN-" in text and "undefined" not in text, text

    after = get_member(workbench, 2)
    assert after["version"] == before["version"] + 1
    wait_text(page, '[data-testid="member-expires"]', after["expiresAt"], timeout=4.0)
    assert wait_history_count(page, history_before + 1, timeout=4.0) == history_before + 1


def test_page_second_renewal_uses_refreshed_version(page, workbench: Workbench):
    before = get_member(workbench, 2)
    load_member_page(page, workbench.frontend_url, 2, "周明远")
    page.fill('[data-testid="amount-cents"]', "9900")

    page.click('[data-testid="renew-button"]')
    _, first_text = wait_message(page, kind="success", contains="RN-", timeout=4.0)

    page.click('[data-testid="renew-button"]')
    deadline = time.time() + 4.0
    second_text = first_text
    while time.time() < deadline:
        locator = page.locator('[data-testid="message"]')
        if locator.count() > 0:
            second_text = locator.inner_text()
            if second_text != first_text:
                break
        time.sleep(0.05)
    assert second_text != first_text, "second renewal produced no new message"
    assert "续费成功" in second_text and "RN-" in second_text and "undefined" not in second_text, second_text

    after = get_member(workbench, 2)
    assert parse_dt(after["expiresAt"]) == expected_expiry_after(
        before["expiresAt"], workbench.cfg.renewal_days, count=2
    )
    assert after["version"] == before["version"] + 2
    wait_text(page, '[data-testid="member-expires"]', after["expiresAt"], timeout=4.0)


def test_page_conflict_409_shows_error_and_no_success(page, workbench: Workbench):
    load_member_page(page, workbench.frontend_url, 2, "周明远")

    status, external = post_renewal(workbench, 2, 9900)
    assert status == 200, external
    after_external = get_member(workbench, 2)
    history_after_external = get_history(workbench, 2)["total"]

    # 页面持有的是过期版本号；再次提交应收到 409 并提示刷新，而不是显示成功。
    page.fill('[data-testid="amount-cents"]', "8800")
    page.click('[data-testid="renew-button"]')
    kind, text = wait_message(page, timeout=4.0)
    assert kind == "error", (kind, text)
    assert "刷新" in text, text
    assert "续费成功" not in text, text

    after = get_member(workbench, 2)
    assert after["expiresAt"] == after_external["expiresAt"]
    assert after["version"] == after_external["version"]
    assert get_history(workbench, 2)["total"] == history_after_external


def test_page_zero_amount_shows_error(page, workbench: Workbench):
    before = get_member(workbench, 2)
    load_member_page(page, workbench.frontend_url, 2, "周明远")
    page.fill('[data-testid="amount-cents"]', "0")
    page.click('[data-testid="renew-button"]')
    kind, text = wait_message(page, timeout=4.0)
    assert kind == "error", (kind, text)
    assert "金额" in text or "大于 0" in text, text
    assert "续费成功" not in text, text

    after = get_member(workbench, 2)
    assert after["expiresAt"] == before["expiresAt"]
    assert after["version"] == before["version"]
