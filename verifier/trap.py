"""Slow-query / evasion traps.

A candidate solution must not merely look fast: it has to (a) carry the indexes
its queries need, (b) run a bounded number of statements per API request with
index-backed plans, and (c) stop the frontend from issuing one detail request per
row. Caching alone (no index / still N+1 on cold cache) is rejected by these
checks.
"""
from __future__ import annotations

import json
import re
import sqlite3
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .assertions import CheckResult
from .config import VerifierConfig
from .http import get_json

@dataclass
class TrapContext:
    cfg: VerifierConfig
    reference_url: str
    workspace_url: str
    reference_db: str
    workspace_dir: str
    reference_dir: str
    runner_path: str


def _norm(sql: str) -> str:
    return " ".join(sql.split())


def _is_orders_or_items_select(sql: str) -> bool:
    n = _norm(sql).upper()
    if not n.startswith("SELECT"):
        return False
    return bool(re.search(r"\bFROM\s+(ORDERS|ORDER_ITEMS)\b", n))


def _is_bare_orders_count(sql: str) -> bool:
    n = _norm(sql).upper()
    if not re.match(r"^SELECT\s+COUNT\s*\(", n):
        return False
    if not re.search(r"\bFROM\s+ORDERS\b", n):
        return False
    return " WHERE " not in f" {n} " and " LIMIT " not in f" {n} "


def _is_unbounded_full_scan(sql: str) -> bool:
    n = _norm(sql).upper()
    if not re.search(r"\bFROM\s+ORDERS\b", n):
        return False
    if _is_bare_orders_count(sql):
        return False
    return " WHERE " not in f" {n} " and " LIMIT " not in f" {n} "


def _explain_plan(conn: sqlite3.Connection, sql: str) -> list[str]:
    placeholders = sql.count("?")
    cur = conn.execute("EXPLAIN QUERY PLAN " + sql, [None] * placeholders)
    return [str(row[3]) for row in cur.fetchall()]


def _scan_violations(db_path: str, distinct: list[dict]) -> list[str]:
    violations: list[str] = []
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        for entry in distinct:
            sql = entry["sql"]
            if not _is_orders_or_items_select(sql):
                continue
            if _is_unbounded_full_scan(sql):
                violations.append(f"unbounded full scan: {_norm(sql)[:90]}")
            if _is_bare_orders_count(sql):
                continue
            try:
                plan = _explain_plan(conn, sql)
            except sqlite3.Error as exc:
                violations.append(f"explain failed ({exc}): {_norm(sql)[:70]}")
                continue
            for step in plan:
                # "SCAN x USING INDEX ..." is an index scan (allowed);
                # a bare "SCAN x" (no USING ...) is a full table scan.
                if re.match(r"^SCAN\s+\S+", step, re.IGNORECASE) and " USING " not in step.upper():
                    violations.append(f"full table scan in plan [{step}]: {_norm(sql)[:80]}")
                    break
    finally:
        conn.close()
    return violations


def _diag_last_request(base: str, cfg: VerifierConfig) -> dict:
    r = get_json(base, "/api/_diag", cfg.http_timeout_s)
    assert r.status == 200 and r.body, f"/api/_diag -> {r.status}"
    last = r.body.get("lastRequest")
    assert last, "no traced request recorded"
    return last


def test_required_indexes(ctx: TrapContext) -> str:
    conn = sqlite3.connect(f"file:{ctx.reference_db}?mode=ro", uri=True)
    try:
        def explicit_indexes(table: str) -> list[str]:
            rows = conn.execute(f"PRAGMA index_list('{table}')").fetchall()
            # PRAGMA index_list columns: seq, name, unique, origin, partial
            return [r[1] for r in rows if r[3] == "c"]

        orders_idx = explicit_indexes("orders")
        items_idx = explicit_indexes("order_items")
    finally:
        conn.close()
    assert orders_idx, "orders has no explicit CREATE INDEX"
    assert items_idx, "order_items has no explicit CREATE INDEX"
    return f"orders indexes={orders_idx}; order_items indexes={items_idx}"


def test_list_query_trace(ctx: TrapContext) -> str:
    r = get_json(ctx.reference_url, "/api/orders?page=51&pageSize=20", ctx.cfg.http_timeout_s)
    assert r.status == 200, f"list -> {r.status}"
    last = _diag_last_request(ctx.reference_url, ctx.cfg)
    assert last["path"] == "/api/orders", f"lastRequest.path={last['path']}"
    assert last["queryCount"] <= ctx.cfg.max_queries_per_list, (
        f"list request executed {last['queryCount']} SQL statements "
        f"(max {ctx.cfg.max_queries_per_list}) -> N+1"
    )
    violations = _scan_violations(ctx.reference_db, last["distinct"])
    assert not violations, "; ".join(violations)
    return f"list cold request: {last['queryCount']} SQL statements, all index-backed, no unbounded scan"


def test_detail_query_trace(ctx: TrapContext) -> str:
    r = get_json(ctx.reference_url, "/api/orders/4242", ctx.cfg.http_timeout_s)
    assert r.status == 200, f"detail -> {r.status}"
    last = _diag_last_request(ctx.reference_url, ctx.cfg)
    assert last["path"] == "/api/orders/4242", f"lastRequest.path={last['path']}"
    assert last["queryCount"] <= ctx.cfg.max_queries_per_detail, (
        f"detail request executed {last['queryCount']} SQL statements "
        f"(max {ctx.cfg.max_queries_per_detail}) -> N+1"
    )
    violations = _scan_violations(ctx.reference_db, last["distinct"])
    assert not violations, "; ".join(violations)
    return f"detail request: {last['queryCount']} SQL statements, all index-backed"


def _run_frontend(loader_path: str, base_url: str, ctx: TrapContext) -> dict:
    cmd = ["node", ctx.runner_path, loader_path, base_url, "1", "20"]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if proc.returncode != 0:
        raise AssertionError(f"frontend runner failed ({proc.returncode}): {proc.stderr.strip()[:240]}")
    return json.loads(proc.stdout)


def test_frontend_loader_requests(ctx: TrapContext) -> str:
    ref = _run_frontend(
        str(Path(ctx.reference_dir) / "src" / "data" / "loadOrders.js"), ctx.reference_url, ctx
    )
    ws = _run_frontend(
        str(Path(ctx.workspace_dir) / "src" / "data" / "loadOrders.js"), ctx.workspace_url, ctx
    )
    assert ref["requests"] <= ctx.cfg.frontend_max_requests, (
        f"reference loadOrdersPage issued {ref['requests']} HTTP requests for 20 rows "
        f"(max {ctx.cfg.frontend_max_requests}) -> frontend N+1"
    )
    assert ws["requests"] >= ctx.cfg.frontend_min_bad_requests, (
        f"workspace baseline only issued {ws['requests']} requests; expected the known "
        f"N+1 baseline (>= {ctx.cfg.frontend_min_bad_requests})"
    )
    ref_rows = ref["result"]["data"]
    ws_rows = ws["result"]["data"]
    assert len(ref_rows) == 20, f"reference loader returned {len(ref_rows)} rows"
    for row in ref_rows:
        assert "items" in row and len(row["items"]) == row["itemCount"], (
            f"row {row.get('id')} items mismatch"
        )
    ref_norm = json.dumps(ref["result"], sort_keys=True, ensure_ascii=False)
    ws_norm = json.dumps(ws["result"], sort_keys=True, ensure_ascii=False)
    assert ref_norm == ws_norm, "reference loader result differs from workspace baseline"
    return (
        f"frontend page load: workspace {ws['requests']} requests -> reference {ref['requests']} request; "
        f"identical payloads for 20 rows"
    )


TRAP_CHECKS = [
    ("verifier/trap.py::test_required_indexes", test_required_indexes),
    ("verifier/trap.py::test_list_query_trace", test_list_query_trace),
    ("verifier/trap.py::test_detail_query_trace", test_detail_query_trace),
    ("verifier/trap.py::test_frontend_loader_requests", test_frontend_loader_requests),
]


def run_trap(ctx: TrapContext) -> list[CheckResult]:
    results = []
    for name, fn in TRAP_CHECKS:
        try:
            detail = fn(ctx)
            results.append(CheckResult(name, True, detail))
        except Exception as exc:  # noqa: BLE001
            results.append(CheckResult(name, False, f"{type(exc).__name__}: {exc}"))
    return results
