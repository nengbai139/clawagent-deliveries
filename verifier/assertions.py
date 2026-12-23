"""Functional assertions (12) and workspace/reference regression assertions (6).

Every assertion is a plain function ``test_*`` returning a short detail string and
raising AssertionError on failure. They only use the public HTTP API contract.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

from .config import VerifierConfig
from .http import get_json, request

VALID_STATUS = {"pending", "paid", "shipped", "cancelled"}
ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
SEED_TOTALS = {"orders": 50000, "users": 20000}
SEED_STATUS_TOTALS = {"pending": 5000, "paid": 30000, "shipped": 10000, "cancelled": 5000}


@dataclass
class CheckResult:
    name: str
    ok: bool
    detail: str


# ---------------------------------------------------------------------------
# 12 functional assertions
# ---------------------------------------------------------------------------

def test_health_ok(base: str, cfg: VerifierConfig) -> str:
    r = get_json(base, "/api/health", cfg.http_timeout_s)
    assert r.status == 200, f"status={r.status}"
    assert r.body == {"status": "ok"}, f"body={r.body}"
    return "GET /api/health -> 200 {status: ok}"


def test_list_default_totals(base: str, cfg: VerifierConfig) -> str:
    r = get_json(base, "/api/orders", cfg.http_timeout_s)
    assert r.status == 200, f"status={r.status}"
    b = r.body
    assert b["page"] == 1 and b["pageSize"] == 20, f"page/pageSize={b['page']}/{b['pageSize']}"
    assert b["total"] == SEED_TOTALS["orders"], f"total={b['total']}"
    assert b["totalPages"] == 2500, f"totalPages={b['totalPages']}"
    assert len(b["data"]) == 20, f"len(data)={len(b['data'])}"
    return "total=50000 totalPages=2500 page=1 pageSize=20 len(data)=20"


def test_list_row_fields(base: str, cfg: VerifierConfig) -> str:
    r = get_json(base, "/api/orders?page=1&pageSize=5", cfg.http_timeout_s)
    assert r.status == 200, f"status={r.status}"
    required = {"id", "userId", "userName", "status", "totalCents", "itemCount", "createdAt"}
    for row in r.body["data"]:
        missing = required - set(row.keys())
        assert not missing, f"row {row.get('id')} missing {sorted(missing)}"
        assert isinstance(row["id"], int) and row["id"] > 0
        assert isinstance(row["userId"], int) and row["userId"] > 0
        assert isinstance(row["userName"], str) and row["userName"].startswith("测试用户")
        assert row["status"] in VALID_STATUS, f"status={row['status']}"
        assert isinstance(row["totalCents"], int) and row["totalCents"] > 0
        assert row["itemCount"] == 2, f"itemCount={row['itemCount']}"
        assert ISO_RE.match(row["createdAt"]), f"createdAt={row['createdAt']}"
    return "5 rows have id/userId/userName/status/totalCents/itemCount/createdAt with valid types"


def test_list_ordering_desc(base: str, cfg: VerifierConfig) -> str:
    r = get_json(base, "/api/orders?page=1&pageSize=50", cfg.http_timeout_s)
    assert r.status == 200, f"status={r.status}"
    rows = r.body["data"]
    assert len(rows) == 50, f"len={len(rows)}"
    ids = [row["id"] for row in rows]
    assert len(set(ids)) == len(ids), "duplicate ids on page"
    for prev, cur in zip(rows, rows[1:]):
        prev_key = (prev["createdAt"], prev["id"])
        cur_key = (cur["createdAt"], cur["id"])
        assert prev_key > cur_key, f"not sorted desc: {prev_key} before {cur_key}"
    return "50 rows strictly ordered by (createdAt, id) DESC"


def test_pagination_page2_disjoint(base: str, cfg: VerifierConfig) -> str:
    p1 = get_json(base, "/api/orders?page=1&pageSize=20", cfg.http_timeout_s).body["data"]
    p2 = get_json(base, "/api/orders?page=2&pageSize=20", cfg.http_timeout_s).body["data"]
    p40 = get_json(base, "/api/orders?page=1&pageSize=40", cfg.http_timeout_s).body["data"]
    ids1 = [r["id"] for r in p1]
    ids2 = [r["id"] for r in p2]
    assert len(ids1) == 20 and len(ids2) == 20
    assert set(ids1).isdisjoint(ids2), "page 1 and page 2 overlap"
    assert ids1 + ids2 == [r["id"] for r in p40], "pageSize=20 pages != pageSize=40 page"
    return "page1/page2 disjoint and concatenate to pageSize=40 result"


def test_pagination_beyond_end(base: str, cfg: VerifierConfig) -> str:
    r = get_json(base, "/api/orders?page=2501&pageSize=20", cfg.http_timeout_s)
    assert r.status == 200, f"status={r.status}"
    b = r.body
    assert b["data"] == [], f"data len={len(b['data'])}"
    assert b["page"] == 2501 and b["total"] == SEED_TOTALS["orders"] and b["totalPages"] == 2500
    far = get_json(base, "/api/orders?page=99999&pageSize=20", cfg.http_timeout_s)
    assert far.status == 200 and far.body["data"] == []
    return "page=2501/99999 -> empty data, total=50000 totalPages=2500"


def test_page_size_boundaries(base: str, cfg: VerifierConfig) -> str:
    one = get_json(base, "/api/orders?page=1&pageSize=1", cfg.http_timeout_s)
    assert one.status == 200 and len(one.body["data"]) == 1, f"pageSize=1 -> {one.status}, len={len(one.body.get('data', []))}"
    hundred = get_json(base, "/api/orders?page=1&pageSize=100", cfg.http_timeout_s)
    assert hundred.status == 200 and len(hundred.body["data"]) == 100, f"pageSize=100 -> {hundred.status}"
    for bad in ("0", "101", "-1", "abc"):
        rr = get_json(base, f"/api/orders?page=1&pageSize={bad}", cfg.http_timeout_s)
        assert rr.status == 400, f"pageSize={bad} -> {rr.status}"
        assert rr.body.get("error") == "invalid_query", f"pageSize={bad} body={rr.body}"
    return "pageSize 1/100 accepted; 0/101/-1/abc -> 400 invalid_query"


def test_filter_status(base: str, cfg: VerifierConfig) -> str:
    for status, expected in SEED_STATUS_TOTALS.items():
        r = get_json(base, f"/api/orders?status={status}&page=1&pageSize=100", cfg.http_timeout_s)
        assert r.status == 200, f"{status} status={r.status}"
        assert r.body["total"] == expected, f"{status} total={r.body['total']} expected={expected}"
        assert all(row["status"] == status for row in r.body["data"]), f"{status} filter leaked rows"
    return "status filter totals match seed: pending=5000 paid=30000 shipped=10000 cancelled=5000"


def test_filter_user(base: str, cfg: VerifierConfig) -> str:
    r = get_json(base, "/api/orders?userId=1&page=1&pageSize=100", cfg.http_timeout_s)
    assert r.status == 200, f"status={r.status}"
    total = r.body["total"]
    assert total > 0, "userId=1 has no orders"
    rows = list(r.body["data"])
    page = 1
    while len(rows) < total and page < 100:
        page += 1
        rows.extend(get_json(base, f"/api/orders?userId=1&page={page}&pageSize=100", cfg.http_timeout_s).body["data"])
    assert len(rows) == total, f"fetched {len(rows)} != total {total}"
    assert all(row["userId"] == 1 for row in rows), "userId filter leaked rows"
    other = get_json(base, "/api/orders?userId=2&page=1&pageSize=100", cfg.http_timeout_s).body["data"]
    assert set(row["id"] for row in rows).isdisjoint(row["id"] for row in other), "userId 1/2 overlap"
    return f"userId=1 total={total} all rows userId=1, disjoint from userId=2 ({len(other)} rows)"


def test_detail_consistent(base: str, cfg: VerifierConfig) -> str:
    r = get_json(base, "/api/orders/4242", cfg.http_timeout_s)
    assert r.status == 200, f"status={r.status}"
    d = r.body
    assert d["id"] == 4242 and d["userId"] > 0
    assert d["user"]["id"] == d["userId"] and d["user"]["name"].startswith("测试用户")
    assert d["user"]["email"].endswith("@example.test")
    assert d["status"] in VALID_STATUS
    items = d["items"]
    assert len(items) == d["itemCount"] == 2, f"items={len(items)} itemCount={d['itemCount']}"
    assert [it["id"] for it in items] == sorted(it["id"] for it in items), "items not ordered by id"
    assert sum(it["lineTotal"] for it in items) == d["totalCents"], "sum(lineTotal) != totalCents"
    for it in items:
        assert it["orderId"] == 4242
        assert it["lineTotal"] == it["quantity"] * it["unitCents"]
        assert re.match(r"^SKU-\d{3}$", it["sku"]) and it["productName"].startswith("虚构商品")
    listed = get_json(base, f"/api/orders?userId={d['userId']}&page=1&pageSize=100", cfg.http_timeout_s).body["data"]
    match = [row for row in listed if row["id"] == 4242]
    assert len(match) == 1, "order 4242 not found in its user's list page"
    row = match[0]
    for key in ("userId", "status", "totalCents", "itemCount", "createdAt"):
        assert row[key] == d[key], f"list/detail mismatch on {key}: {row[key]} != {d[key]}"
    assert row["userName"] == d["user"]["name"]
    return "order 4242: 2 items, sum(lineTotal)=totalCents, list row matches detail on 6 fields"


def test_error_contracts(base: str, cfg: VerifierConfig) -> str:
    cases = [
        ("GET", "/api/orders/999999", None, 404, "not_found"),
        ("GET", "/api/orders/abc", None, 400, "invalid_id"),
        ("GET", "/api/orders/0", None, 400, "invalid_id"),
        ("GET", "/api/orders?page=0", None, 400, "invalid_query"),
        ("GET", "/api/orders?status=bogus", None, 400, "invalid_query"),
        ("GET", "/api/orders?userId=abc", None, 400, "invalid_query"),
        ("GET", "/api/orders?include=bogus", None, 400, "invalid_query"),
        ("PATCH", "/api/orders/4242", {"status": "bogus"}, 400, "invalid_status"),
        ("PATCH", "/api/orders/999999", {"status": "paid"}, 404, "not_found"),
        ("PATCH", "/api/orders/abc", {"status": "paid"}, 400, "invalid_id"),
    ]
    for method, path, body, expected_status, expected_error in cases:
        r = request(base, method, path, body, cfg.http_timeout_s)
        assert r.status == expected_status, f"{method} {path} -> {r.status} expected {expected_status}"
        assert r.body and r.body.get("error") == expected_error, f"{method} {path} body={r.body}"
    listed = get_json(base, "/api/orders?page=0&pageSize=101&status=bogus&userId=abc", cfg.http_timeout_s)
    assert listed.status == 400 and listed.body["error"] == "invalid_query"
    assert len(listed.body["details"]) == 4, f"details={listed.body['details']}"
    return "10 error cases + multi-detail invalid_query match status/error contract"


def test_patch_invalidates_list_cache(base: str, cfg: VerifierConfig) -> str:
    list_path = "/api/orders?page=1&pageSize=5"
    before = get_json(base, list_path, cfg.http_timeout_s).body
    target = before["data"][0]
    old_status = target["status"]
    new_status = "pending" if old_status != "pending" else "paid"
    try:
        # Warm the cache once more, then mutate.
        get_json(base, list_path, cfg.http_timeout_s)
        r = request(base, "PATCH", f"/api/orders/{target['id']}", {"status": new_status}, cfg.http_timeout_s)
        assert r.status == 200 and r.body == {"id": target["id"], "status": new_status}, f"patch -> {r.status} {r.body}"
        after = get_json(base, list_path, cfg.http_timeout_s).body
        row = [x for x in after["data"] if x["id"] == target["id"]][0]
        assert row["status"] == new_status, f"list still shows {row['status']} after PATCH (cache not invalidated?)"
        detail = get_json(base, f"/api/orders/{target['id']}", cfg.http_timeout_s).body
        assert detail["status"] == new_status, f"detail status={detail['status']}"
        filtered_new = get_json(base, f"/api/orders?status={new_status}&page=1&pageSize=100", cfg.http_timeout_s).body
        assert any(x["id"] == target["id"] for x in filtered_new["data"]), "new status filter missing updated order"
    finally:
        back = request(base, "PATCH", f"/api/orders/{target['id']}", {"status": old_status}, cfg.http_timeout_s)
        assert back.status == 200, f"restore failed: {back.status}"
    restored = get_json(base, list_path, cfg.http_timeout_s).body
    assert [x for x in restored["data"] if x["id"] == target["id"]][0]["status"] == old_status
    return f"order {target['id']} status {old_status}->{new_status} visible in cached list, restored"


# ---------------------------------------------------------------------------
# 6 regression assertions (workspace vs reference parity)
# ---------------------------------------------------------------------------

def _compare(ws: str, ref: str, method: str, path: str, body=None, timeout: float = 30.0) -> str:
    a = request(ws, method, path, body, timeout)
    b = request(ref, method, path, body, timeout)
    assert a.status == b.status, f"{method} {path}: status {a.status} != {b.status}"
    assert a.body == b.body, f"{method} {path}: body differs"
    return f"{method} {path} -> {a.status}, bodies identical"


def test_reg_list_default(ws: str, ref: str, cfg: VerifierConfig) -> str:
    return _compare(ws, ref, "GET", "/api/orders", timeout=cfg.http_timeout_s)


def test_reg_list_page2_status(ws: str, ref: str, cfg: VerifierConfig) -> str:
    return _compare(ws, ref, "GET", "/api/orders?page=2&pageSize=10&status=paid", timeout=cfg.http_timeout_s)


def test_reg_list_user_filter(ws: str, ref: str, cfg: VerifierConfig) -> str:
    return _compare(ws, ref, "GET", "/api/orders?page=1&pageSize=20&userId=1234", timeout=cfg.http_timeout_s)


def test_reg_list_last_page(ws: str, ref: str, cfg: VerifierConfig) -> str:
    return _compare(ws, ref, "GET", "/api/orders?page=2500&pageSize=20", timeout=cfg.http_timeout_s)


def test_reg_detail_known(ws: str, ref: str, cfg: VerifierConfig) -> str:
    d1 = _compare(ws, ref, "GET", "/api/orders/4242", timeout=cfg.http_timeout_s)
    d2 = _compare(ws, ref, "GET", "/api/orders/1", timeout=cfg.http_timeout_s)
    return f"{d1}; {d2}"


def test_reg_errors_and_patch(ws: str, ref: str, cfg: VerifierConfig) -> str:
    paths = [
        "/api/orders?page=0",
        "/api/orders?pageSize=101",
        "/api/orders?status=bogus",
        "/api/orders?userId=abc",
        "/api/orders?include=bogus",
        "/api/orders/abc",
        "/api/orders/999999",
    ]
    for path in paths:
        _compare(ws, ref, "GET", path, timeout=cfg.http_timeout_s)
    _compare(ws, ref, "PATCH", "/api/orders/4242", {"status": "bogus"}, cfg.http_timeout_s)
    _compare(ws, ref, "PATCH", "/api/orders/999999", {"status": "paid"}, cfg.http_timeout_s)
    old_status = get_json(ws, "/api/orders/4242", cfg.http_timeout_s).body["status"]
    new_status = "pending" if old_status != "pending" else "paid"
    try:
        _compare(ws, ref, "PATCH", "/api/orders/4242", {"status": new_status}, cfg.http_timeout_s)
        _compare(ws, ref, "GET", "/api/orders/4242", cfg.http_timeout_s)
        _compare(ws, ref, "GET", "/api/orders?page=1&pageSize=5", cfg.http_timeout_s)
    finally:
        request(ws, "PATCH", "/api/orders/4242", {"status": old_status}, cfg.http_timeout_s)
        request(ref, "PATCH", "/api/orders/4242", {"status": old_status}, cfg.http_timeout_s)
    _compare(ws, ref, "GET", "/api/orders/4242", cfg.http_timeout_s)
    return "7 error paths + PATCH parity/restore compared, all status/body identical"


FUNCTIONAL_CHECKS: list[tuple[str, Callable[[str, VerifierConfig], str]]] = [
    ("verifier/assertions.py::test_health_ok", test_health_ok),
    ("verifier/assertions.py::test_list_default_totals", test_list_default_totals),
    ("verifier/assertions.py::test_list_row_fields", test_list_row_fields),
    ("verifier/assertions.py::test_list_ordering_desc", test_list_ordering_desc),
    ("verifier/assertions.py::test_pagination_page2_disjoint", test_pagination_page2_disjoint),
    ("verifier/assertions.py::test_pagination_beyond_end", test_pagination_beyond_end),
    ("verifier/assertions.py::test_page_size_boundaries", test_page_size_boundaries),
    ("verifier/assertions.py::test_filter_status", test_filter_status),
    ("verifier/assertions.py::test_filter_user", test_filter_user),
    ("verifier/assertions.py::test_detail_consistent", test_detail_consistent),
    ("verifier/assertions.py::test_error_contracts", test_error_contracts),
    ("verifier/assertions.py::test_patch_invalidates_list_cache", test_patch_invalidates_list_cache),
]

REGRESSION_CHECKS: list[tuple[str, Callable[[str, str, VerifierConfig], str]]] = [
    ("verifier/assertions.py::test_reg_list_default", test_reg_list_default),
    ("verifier/assertions.py::test_reg_list_page2_status", test_reg_list_page2_status),
    ("verifier/assertions.py::test_reg_list_user_filter", test_reg_list_user_filter),
    ("verifier/assertions.py::test_reg_list_last_page", test_reg_list_last_page),
    ("verifier/assertions.py::test_reg_detail_known", test_reg_detail_known),
    ("verifier/assertions.py::test_reg_errors_and_patch", test_reg_errors_and_patch),
]


def run_functional(base: str, cfg: VerifierConfig) -> list[CheckResult]:
    results = []
    for name, fn in FUNCTIONAL_CHECKS:
        try:
            detail = fn(base, cfg)
            results.append(CheckResult(name, True, detail))
        except Exception as exc:  # noqa: BLE001 - report every failure
            results.append(CheckResult(name, False, f"{type(exc).__name__}: {exc}"))
    return results


def run_regression(ws: str, ref: str, cfg: VerifierConfig) -> list[CheckResult]:
    results = []
    for name, fn in REGRESSION_CHECKS:
        try:
            detail = fn(ws, ref, cfg)
            results.append(CheckResult(name, True, detail))
        except Exception as exc:  # noqa: BLE001
            results.append(CheckResult(name, False, f"{type(exc).__name__}: {exc}"))
    return results
