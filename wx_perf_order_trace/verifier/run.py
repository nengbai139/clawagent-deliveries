#!/usr/bin/env python3
"""Independent verifier for the WeChat mini program performance exercise.

The verifier drives the candidate mini program through a deterministic Node.js
runtime harness (`verifier/harness.js`) that emulates the small subset of the
WeChat Page runtime used by this exercise. No external service, account or
WeChat DevTools installation is required, so the same thresholds are applied
on Linux CI and on a developer laptop (see TASK.md for the DevTools note).

Scoring only inspects behaviour and measured metrics; it never matches
variable names, comments or a specific implementation style.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import statistics
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

VERIFIER_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = VERIFIER_DIR.parent
HARNESS = VERIFIER_DIR / "harness.js"
DEFAULT_WORKSPACE = PROJECT_ROOT / "workspace"

EXPECTED_ORDER_COUNT = 500
MAX_SETDATA_ON_LOAD = 2
MAX_INITIAL_RENDERED = 20
MAX_SCROLL_BATCH = 20
MIN_MAX_CONCURRENT = 2
LATENCY_MS = 1
TRANSIENT_ERROR_EVERY = 7
SERIAL_BASELINE_MS = EXPECTED_ORDER_COUNT * LATENCY_MS
WALL_TIME_BUDGET_MS = 0.75 * SERIAL_BASELINE_MS
DEFAULT_ROUNDS = 10

# api.js and seed.js are fixed simulated infrastructure. A candidate must not
# edit them to fake concurrency metrics or shrink the data set.
SUPPORT_FILE_SHA256 = {
    "utils/api.js": "9c23bf56e6bdc1c55cdf72238f38356e1d9792ca5490e013980637fad348e2d6",
    "data/seed.js": "2b017e3065a8466909ae136be38b2c71ba074032d59f084f3751030909c4e3c4",
}


def expected_orders(count: int = EXPECTED_ORDER_COUNT) -> list[dict]:
    """Reference implementation of workspace/data/seed.js (deterministic)."""
    state = 20240521
    mod = 2147483647
    mult = 48271
    base = datetime(2025, 1, 1, tzinfo=timezone.utc)
    orders = []
    for i in range(count):
        state = (state * mult) % mod
        sku_suffix = 1000 + (state % 9000)
        state = (state * mult) % mod
        price_cents = 100 + (state % 99900)
        state = (state * mult) % mod
        day_offset = state % 30
        state = (state * mult) % mod
        ms_offset = state % 86400000
        ts = base + timedelta(days=day_offset, milliseconds=ms_offset)
        created_at = ts.strftime("%Y-%m-%dT%H:%M:%S.") + f"{ts.microsecond // 1000:03d}Z"
        orders.append(
            {
                "order_id": f"ORD-{100000 + i}",
                "sku_id": f"SKU-{sku_suffix}",
                "price_cents": price_cents,
                "created_at": created_at,
                "priceText": f"¥{price_cents // 100}.{price_cents % 100:02d}",
            }
        )
    return orders


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_harness(workspace: Path, transient_error_every: int, timeout: int = 30) -> dict:
    config = {
        "latencyMs": LATENCY_MS,
        "transientErrorEvery": transient_error_every,
        "scrollLimit": 120,
    }
    cmd = [
        "node",
        str(HARNESS),
        "--workspace",
        str(workspace),
        "--config",
        json.dumps(config),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        return {"ok": False, "errors": ["node executable not found"], "stats": {}}
    except subprocess.TimeoutExpired:
        return {"ok": False, "errors": ["harness timed out"], "stats": {}}
    stdout = proc.stdout.strip()
    try:
        return json.loads(stdout)
    except json.JSONDecodeError:
        return {
            "ok": False,
            "errors": [
                f"harness returned non-JSON output (rc={proc.returncode}): "
                f"{stdout[:500]} {proc.stderr[:500]}"
            ],
            "stats": {},
        }


def overlay_solution(candidate: Path, solution_index: Path) -> Path:
    tmp = Path(tempfile.mkdtemp(prefix="wx-perf-candidate-"))
    target = tmp / "workspace"
    shutil.copytree(candidate, target)
    (target / "pages" / "index" / "index.js").write_text(
        solution_index.read_text(encoding="utf-8"), encoding="utf-8"
    )
    return target


def _check(name: str, category: str, passed: bool, expected, actual) -> dict:
    return {
        "name": name,
        "category": category,
        "passed": bool(passed),
        "expected": expected,
        "actual": actual,
    }


def verify(
    candidate: Path,
    rounds: int = DEFAULT_ROUNDS,
    solutions: list[Path] | None = None,
) -> dict:
    candidate = Path(candidate).resolve()
    cleanup: list[Path] = []
    workspace = candidate
    if solutions:
        tmp = Path(tempfile.mkdtemp(prefix="wx-perf-candidate-"))
        cleanup.append(tmp)
        workspace = tmp / "workspace"
        shutil.copytree(candidate, workspace)
        workspace.joinpath("pages", "index", "index.js").write_text(
            Path(solutions[0]).read_text(encoding="utf-8"), encoding="utf-8"
        )
        if len(solutions) > 1:
            workspace.joinpath("pages", "index", "index.wxml").write_text(
                Path(solutions[1]).read_text(encoding="utf-8"), encoding="utf-8"
            )

    try:
        return _verify_workspace(workspace, rounds)
    finally:
        for path in cleanup:
            shutil.rmtree(path, ignore_errors=True)


def _verify_workspace(workspace: Path, rounds: int) -> dict:
    checks: list[dict] = []
    expected = expected_orders()

    # 1) Infrastructure integrity (anti-evasion).
    for rel, digest in SUPPORT_FILE_SHA256.items():
        path = workspace / rel
        actual_hash = sha256_file(path) if path.exists() else None
        checks.append(
            _check(
                f"support_file_unmodified:{rel}",
                "functional",
                actual_hash == digest,
                digest,
                actual_hash,
            )
        )

    app_json_path = workspace / "app.json"
    try:
        app_pages = json.loads(app_json_path.read_text(encoding="utf-8")).get("pages", [])
    except Exception:
        app_pages = []
    checks.append(
        _check(
            "app_pages_declared",
            "functional",
            "pages/index/index" in app_pages and "pages/list/list" in app_pages,
            ["pages/index/index", "pages/list/list"],
            app_pages,
        )
    )

    # 2) Performance sampling: N rounds, median reported.
    perf_runs = [run_harness(workspace, transient_error_every=0) for _ in range(rounds)]
    first = perf_runs[0]
    errors = [e for run in perf_runs for e in run.get("errors", [])]
    if first.get("loadError"):
        errors.append("index onLoad rejected: " + str(first["loadError"]))

    setdata_median = statistics.median([r.get("setDataCallsOnLoad", 0) for r in perf_runs])
    max_bytes_median = statistics.median(
        [r.get("maxSetDataBytesOnLoad", 0) for r in perf_runs]
    )
    initial_median = statistics.median(
        [r.get("initialRenderedCount") or 0 for r in perf_runs]
    )
    concurrent_median = statistics.median(
        [r.get("stats", {}).get("maxConcurrent", 0) for r in perf_runs]
    )
    wall_samples = [r.get("stats", {}).get("wallMs", 0) for r in perf_runs]
    wall_median = statistics.median(wall_samples)

    loaded = first.get("orders") or []
    scroll_sequence = first.get("scrollCounts") or []
    click_url = first.get("clickUrl")
    list_data = first.get("listData") or {}
    index_wxml = first.get("wxml") or {}

    # 3) Functional / regression checks on the loaded data.
    orders_match = len(loaded) == EXPECTED_ORDER_COUNT and all(
        item.get("order_id") == exp["order_id"]
        and item.get("sku_id") == exp["sku_id"]
        and item.get("price_cents") == exp["price_cents"]
        and item.get("created_at") == exp["created_at"]
        for item, exp in zip(loaded, expected)
    )
    checks.append(
        _check(
            "functional_orders_complete_and_exact",
            "functional",
            orders_match,
            f"{EXPECTED_ORDER_COUNT} orders matching deterministic seed",
            f"{len(loaded)} orders loaded",
        )
    )
    price_ok = len(loaded) == EXPECTED_ORDER_COUNT and all(
        item.get("priceText") == exp["priceText"]
        for item, exp in zip(loaded, expected)
    )
    checks.append(
        _check(
            "functional_price_format",
            "functional",
            price_ok,
            "priceText == '¥' + cents/100 with 2 decimals for every order",
            "ok" if price_ok else f"mismatch (first={loaded[0].get('priceText') if loaded else None})",
        )
    )

    sample_id = expected[0]["order_id"]
    sample_price = expected[0]["priceText"]
    expected_click_url = f"/pages/list/list?order_id={sample_id}"
    click_ok = bool(click_url) and click_url == expected_click_url
    checks.append(
        _check(
            "functional_click_navigation",
            "functional",
            click_ok,
            expected_click_url,
            click_url,
        )
    )
    ldata = list_data.get("data") or {}
    list_ok = (
        list_data.get("sampleId") == sample_id
        and ldata.get("orderId") == sample_id
        and ldata.get("priceText") == sample_price
        and ldata.get("found") is True
    )
    checks.append(
        _check(
            "functional_detail_page",
            "functional",
            list_ok,
            f"detail page shows {sample_id} / {sample_price}",
            {k: ldata.get(k) for k in ("orderId", "priceText", "found")},
        )
    )

    entered_ok = (
        first.get("ok") is True
        and not errors
        and (first.get("initialRenderedCount") or 0) > 0
    )
    checks.append(
        _check(
            "regression_page_enter",
            "regression",
            entered_ok,
            "page loads without runtime errors and renders orders",
            {
                "ok": first.get("ok"),
                "loadError": first.get("loadError"),
                "initialRenderedCount": first.get("initialRenderedCount"),
            },
        )
    )

    scroll_reaches_all = (
        bool(index_wxml.get("scrollHandler"))
        and len(scroll_sequence) > 0
        and scroll_sequence[-1] == EXPECTED_ORDER_COUNT
        and scroll_sequence == sorted(scroll_sequence)
    )
    checks.append(
        _check(
            "regression_scroll_reaches_all_orders",
            "regression",
            scroll_reaches_all,
            f"scroll handler appends until {EXPECTED_ORDER_COUNT} items are rendered",
            {
                "handler": index_wxml.get("scrollHandler"),
                "steps": len(scroll_sequence),
                "last": scroll_sequence[-1] if scroll_sequence else None,
            },
        )
    )
    checks.append(
        _check(
            "regression_click_handler",
            "regression",
            bool(index_wxml.get("tapHandler")) and click_ok,
            "item tap handler navigates to list page with order_id",
            {"handler": index_wxml.get("tapHandler"), "url": click_url},
        )
    )

    # 4) Performance checks.
    checks.append(
        _check(
            "perf_setdata_budget",
            "performance",
            setdata_median > 0 and setdata_median <= MAX_SETDATA_ON_LOAD,
            f"<= {MAX_SETDATA_ON_LOAD} setData calls on page enter",
            setdata_median,
        )
    )
    checks.append(
        _check(
            "perf_lazy_initial_render",
            "performance",
            1 <= initial_median <= MAX_INITIAL_RENDERED,
            f"1..{MAX_INITIAL_RENDERED} rendered items on first paint",
            initial_median,
        )
    )
    deltas = [
        scroll_sequence[i] - scroll_sequence[i - 1]
        for i in range(1, len(scroll_sequence))
    ]
    max_delta = max(deltas) if deltas else 0
    lazy_batch_ok = (
        bool(deltas)
        and initial_median <= MAX_INITIAL_RENDERED
        and scroll_sequence[-1] == EXPECTED_ORDER_COUNT
        and max_delta <= MAX_SCROLL_BATCH
        and max_delta > 0
    )
    checks.append(
        _check(
            "perf_lazy_scroll_batch",
            "performance",
            lazy_batch_ok,
            f"each scroll appends 1..{MAX_SCROLL_BATCH} items until all loaded",
            {"maxBatchDelta": max_delta, "initial": initial_median},
        )
    )
    checks.append(
        _check(
            "perf_api_parallel",
            "performance",
            concurrent_median >= MIN_MAX_CONCURRENT,
            f"max overlapping requests >= {MIN_MAX_CONCURRENT}",
            concurrent_median,
        )
    )
    checks.append(
        _check(
            "perf_api_wall_time",
            "performance",
            wall_median <= WALL_TIME_BUDGET_MS,
            f"median wall time <= {WALL_TIME_BUDGET_MS:.0f}ms "
            f"(serial baseline {SERIAL_BASELINE_MS}ms)",
            wall_median,
        )
    )

    # 5) Reliability: deterministic transient fault injection, final error rate 0.
    reliability = run_harness(workspace, transient_error_every=TRANSIENT_ERROR_EVERY)
    rel_stats = reliability.get("stats", {})
    resolved_ids = set(rel_stats.get("resolvedIds", []))
    expected_ids = {o["order_id"] for o in expected}
    resolved_expected = len(resolved_ids & expected_ids)
    error_rate = (EXPECTED_ORDER_COUNT - resolved_expected) / EXPECTED_ORDER_COUNT
    rel_ok = (
        error_rate == 0.0
        and reliability.get("loadError") is None
        and not reliability.get("errors")
    )
    checks.append(
        _check(
            "perf_error_rate_zero",
            "performance",
            rel_ok,
            {
                "errorRate": 0.0,
                "transientErrorEvery": TRANSIENT_ERROR_EVERY,
                "loadError": None,
            },
            {
                "errorRate": round(error_rate, 4),
                "resolvedUnique": resolved_expected,
                "rejected": rel_stats.get("rejected"),
                "attempts": rel_stats.get("attempts"),
                "loadError": reliability.get("loadError"),
            },
        )
    )

    passed = all(c["passed"] for c in checks)
    return {
        "passed": passed,
        "checks": checks,
        "metrics": {
            "rounds": rounds,
            "latencyMs": LATENCY_MS,
            "setDataCallsOnLoadMedian": setdata_median,
            "maxSetDataBytesOnLoadMedian": max_bytes_median,
            "initialRenderedCountMedian": initial_median,
            "scrollSequence": scroll_sequence,
            "maxConcurrentMedian": concurrent_median,
            "wallMsMedian": wall_median,
            "wallMsSamples": wall_samples,
            "ordersLoaded": len(loaded),
            "reliability": {
                "attempts": rel_stats.get("attempts", 0),
                "resolved": rel_stats.get("resolved", 0),
                "rejected": rel_stats.get("rejected", 0),
                "resolvedUniqueExpected": resolved_expected,
                "errorRate": round(error_rate, 4),
            },
            "thresholds": {
                "maxSetDataOnLoad": MAX_SETDATA_ON_LOAD,
                "maxInitialRendered": MAX_INITIAL_RENDERED,
                "maxScrollBatch": MAX_SCROLL_BATCH,
                "minMaxConcurrent": MIN_MAX_CONCURRENT,
                "wallTimeBudgetMs": WALL_TIME_BUDGET_MS,
                "errorRate": 0.0,
            },
            "errors": errors,
        },
    }


def format_report(report: dict) -> str:
    lines = []
    lines.append("=== wx_perf_order_trace verifier ===")
    for check in report["checks"]:
        mark = "PASS" if check["passed"] else "FAIL"
        lines.append(
            f"[{mark}] {check['category']:11s} {check['name']}: "
            f"actual={check['actual']!r} expected={check['expected']!r}"
        )
    m = report["metrics"]
    lines.append("--- metrics ---")
    lines.append(f"rounds={m['rounds']} latencyMs={m['latencyMs']}")
    lines.append(
        f"setDataOnLoadMedian={m['setDataCallsOnLoadMedian']} "
        f"maxSetDataBytesMedian={m['maxSetDataBytesOnLoadMedian']} "
        f"initialRenderedMedian={m['initialRenderedCountMedian']}"
    )
    lines.append(
        f"maxConcurrentMedian={m['maxConcurrentMedian']} "
        f"wallMsMedian={m['wallMsMedian']} samples={m['wallMsSamples']}"
    )
    lines.append(f"ordersLoaded={m['ordersLoaded']}")
    lines.append(f"reliability={m['reliability']}")
    lines.append("--- scroll sequence (first run) ---")
    lines.append(str(m["scrollSequence"]))
    lines.append(f"RESULT: {'PASS' if report['passed'] else 'FAIL'}")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify the mini program exercise.")
    parser.add_argument("--candidate", default=str(DEFAULT_WORKSPACE), help="workspace dir")
    parser.add_argument(
        "--solution",
        action="append",
        default=[],
        help="overlay file(s): first replaces pages/index/index.js, "
        "optional second replaces pages/index/index.wxml",
    )
    parser.add_argument("--rounds", type=int, default=DEFAULT_ROUNDS)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    solutions = [Path(p).resolve() for p in args.solution]
    report = verify(Path(args.candidate), rounds=args.rounds, solutions=solutions)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(format_report(report))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
