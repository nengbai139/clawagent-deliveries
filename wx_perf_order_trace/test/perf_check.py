"""End-to-end checks for order 20235 deliverable: wx_perf_order_trace.

Run from repository root:
    pytest wx_perf_order_trace/test/perf_check.py -v
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = PROJECT_ROOT.parent
VERIFIER_DIR = PROJECT_ROOT / "verifier"
if str(VERIFIER_DIR) not in sys.path:
    sys.path.insert(0, str(VERIFIER_DIR))

import run as verifier  # noqa: E402

WORKSPACE = PROJECT_ROOT / "workspace"
REFERENCE_INDEX = PROJECT_ROOT / "reference_solution" / "pages" / "index" / "index.js"

EXPECTED_SCROLL_REFERENCE = list(range(20, 501, 20))


def _copy_workspace(tmp_path: Path) -> Path:
    dest = tmp_path / "workspace"
    shutil.copytree(WORKSPACE, dest)
    return dest


def _overlay_reference(ws: Path) -> None:
    (ws / "pages" / "index" / "index.js").write_text(
        REFERENCE_INDEX.read_text(encoding="utf-8"), encoding="utf-8"
    )


def _checks_by_name(report: dict) -> dict:
    return {c["name"]: c for c in report["checks"]}


def test_deliverable_artifacts_complete():
    """AC1: task statement, initial workspace, reference solution, verifier."""
    required = [
        PROJECT_ROOT / "TASK.md",
        PROJECT_ROOT / "SOURCES.md",
        PROJECT_ROOT / "LICENSE.md",
        WORKSPACE / "app.json",
        WORKSPACE / "app.js",
        WORKSPACE / "pages" / "index" / "index.js",
        WORKSPACE / "pages" / "index" / "index.wxml",
        WORKSPACE / "pages" / "index" / "index.wxss",
        WORKSPACE / "pages" / "list" / "list.js",
        WORKSPACE / "pages" / "list" / "list.wxml",
        WORKSPACE / "pages" / "list" / "list.wxss",
        WORKSPACE / "utils" / "api.js",
        WORKSPACE / "data" / "seed.js",
        REFERENCE_INDEX,
        PROJECT_ROOT / "verifier" / "run.py",
        PROJECT_ROOT / "verifier" / "harness.js",
        PROJECT_ROOT / "test" / "perf_check.py",
    ]
    missing = [str(p.relative_to(PROJECT_ROOT)) for p in required if not p.exists()]
    assert missing == []
    # Initial workspace must not contain the reference answer verbatim.
    ws_index = (WORKSPACE / "pages" / "index" / "index.js").read_text(encoding="utf-8")
    assert "this._allOrders" not in ws_index
    assert "Promise.all" not in ws_index


def test_environment_self_contained_and_reproducible():
    """AC2: no external services / credentials, deterministic repeated runs."""
    for path in list(WORKSPACE.rglob("*.js")) + list(WORKSPACE.rglob("*.json")):
        text = path.read_text(encoding="utf-8")
        for forbidden in ("http://", "https://", "wx.request", "access_token", "secret"):
            assert forbidden not in text, f"{path} references {forbidden}"

    report_a = verifier.verify(WORKSPACE, rounds=1, solutions=[REFERENCE_INDEX])
    report_b = verifier.verify(WORKSPACE, rounds=1, solutions=[REFERENCE_INDEX])
    assert report_a["passed"] is True
    assert report_b["passed"] is True
    ma, mb = report_a["metrics"], report_b["metrics"]
    assert ma["setDataCallsOnLoadMedian"] == mb["setDataCallsOnLoadMedian"] == 2
    assert ma["initialRenderedCountMedian"] == mb["initialRenderedCountMedian"] == 20
    assert ma["scrollSequence"] == mb["scrollSequence"] == EXPECTED_SCROLL_REFERENCE
    assert ma["maxConcurrentMedian"] == mb["maxConcurrentMedian"]
    assert ma["reliability"]["errorRate"] == mb["reliability"]["errorRate"] == 0.0


def test_reference_solution_passes_all_checks():
    """AC4: reference solution passes (10 rounds, medians, boundary equality)."""
    report = verifier.verify(WORKSPACE, rounds=10, solutions=[REFERENCE_INDEX])
    assert report["passed"] is True, verifier.format_report(report)
    checks = _checks_by_name(report)
    assert all(c["passed"] for c in report["checks"])
    assert checks["perf_setdata_budget"]["actual"] == 2
    assert checks["perf_lazy_initial_render"]["actual"] == 20
    assert checks["perf_lazy_scroll_batch"]["actual"] == {
        "maxBatchDelta": 20,
        "initial": 20,
    }
    assert checks["perf_api_parallel"]["actual"] >= 2
    assert checks["perf_error_rate_zero"]["actual"]["errorRate"] == 0.0
    m = report["metrics"]
    assert m["rounds"] == 10
    assert len(m["wallMsSamples"]) == 10
    assert m["ordersLoaded"] == 500
    assert m["maxSetDataBytesOnLoadMedian"] < 5000


def test_verifier_covers_functional_regression_and_performance():
    """AC3: functional, regression (enter/scroll/click) and perf checks."""
    report = verifier.verify(WORKSPACE, rounds=1, solutions=[REFERENCE_INDEX])
    categories = {c["category"] for c in report["checks"]}
    assert {"functional", "regression", "performance"} <= categories
    names = set(_checks_by_name(report))
    for required in (
        "functional_orders_complete_and_exact",
        "functional_price_format",
        "functional_click_navigation",
        "functional_detail_page",
        "regression_page_enter",
        "regression_scroll_reaches_all_orders",
        "regression_click_handler",
        "perf_setdata_budget",
        "perf_lazy_initial_render",
        "perf_lazy_scroll_batch",
        "perf_api_parallel",
        "perf_api_wall_time",
        "perf_error_rate_zero",
    ):
        assert required in names


def test_workspace_baseline_fails_performance():
    """AC4: unoptimized initial workspace fails all perf checks."""
    report = verifier.verify(WORKSPACE, rounds=2)
    assert report["passed"] is False
    checks = _checks_by_name(report)
    for name in (
        "perf_setdata_budget",
        "perf_lazy_initial_render",
        "perf_lazy_scroll_batch",
        "perf_api_parallel",
        "perf_api_wall_time",
        "perf_error_rate_zero",
    ):
        assert checks[name]["passed"] is False, name
    m = report["metrics"]
    assert m["setDataCallsOnLoadMedian"] == 5
    assert m["initialRenderedCountMedian"] == 500
    assert m["maxConcurrentMedian"] == 1
    assert m["wallMsMedian"] > 375
    assert m["reliability"]["errorRate"] > 0


def test_incomplete_solution_only_setdata_fixed_fails(tmp_path: Path):
    """AC4: fixing only setData batching is not enough."""
    ws = _copy_workspace(tmp_path)
    source = REFERENCE_INDEX.read_text(encoding="utf-8")
    # Keep the parallel fetch retry, but render everything at once and keep
    # the serial loop shape -> still an incomplete implementation.
    incomplete = """const { generateOrders } = require('../../data/seed.js');
const api = require('../../utils/api.js');
function formatPrice(cents) { return '¥' + (cents / 100).toFixed(2); }
Page({
  data: { title: '订单列表', loading: false, total: 0, orders: [] },
  async onLoad() {
    const raw = generateOrders(500);
    const loaded = [];
    for (let i = 0; i < raw.length; i++) {
      const order = await api.fetchOrder(raw[i]);
      loaded.push(Object.assign({}, order, { priceText: formatPrice(order.price_cents) }));
    }
    this.setData({ orders: loaded, total: loaded.length, loading: false });
  },
  onScrollToLower() {},
  onOrderTap(event) {
    wx.navigateTo({ url: '/pages/list/list?order_id=' + event.currentTarget.dataset.id });
  },
});
"""
    (ws / "pages" / "index" / "index.js").write_text(incomplete, encoding="utf-8")
    report = verifier.verify(ws, rounds=1)
    assert report["passed"] is False
    checks = _checks_by_name(report)
    assert checks["perf_setdata_budget"]["passed"] is True
    assert checks["perf_api_parallel"]["passed"] is False
    assert checks["perf_lazy_initial_render"]["passed"] is False
    assert checks["perf_error_rate_zero"]["passed"] is False
    assert source  # keep reference source used only as documentation anchor


def test_evasion_tampered_seed_or_api_fails(tmp_path: Path):
    """AC4: editing fixed seed/api infrastructure to fake metrics fails."""
    ws = _copy_workspace(tmp_path)
    _overlay_reference(ws)
    seed_path = ws / "data" / "seed.js"
    seed_path.write_text(
        seed_path.read_text(encoding="utf-8").replace(
            "return orders;", "return orders.slice(0, 20);"
        ),
        encoding="utf-8",
    )
    report = verifier.verify(ws, rounds=1)
    assert report["passed"] is False
    checks = _checks_by_name(report)
    assert checks["support_file_unmodified:data/seed.js"]["passed"] is False
    assert checks["functional_orders_complete_and_exact"]["passed"] is False


def test_evasion_fabricated_orders_without_api_fails(tmp_path: Path):
    """AC4: bypassing the API (fabricating seed rows) fails API checks."""
    ws = _copy_workspace(tmp_path)
    fabricated = """const { generateOrders } = require('../../data/seed.js');
function formatPrice(cents) { return '¥' + (cents / 100).toFixed(2); }
Page({
  data: { title: '订单列表', loading: false, total: 0, orders: [] },
  onLoad() {
    const all = generateOrders(500).map((o) => Object.assign({}, o, {
      priceText: formatPrice(o.price_cents),
    }));
    this._allOrders = all;
    this.setData({ title: '订单列表', loading: false, total: all.length, orders: all.slice(0, 20) });
  },
  onScrollToLower() {
    const cur = this.data.orders.length;
    if (cur >= 500) return;
    this.setData({ orders: this.data.orders.concat(this._allOrders.slice(cur, cur + 20)) });
  },
  onOrderTap(event) {
    wx.navigateTo({ url: '/pages/list/list?order_id=' + event.currentTarget.dataset.id });
  },
});
"""
    (ws / "pages" / "index" / "index.js").write_text(fabricated, encoding="utf-8")
    report = verifier.verify(ws, rounds=1)
    assert report["passed"] is False
    checks = _checks_by_name(report)
    assert checks["perf_api_parallel"]["passed"] is False
    assert checks["perf_error_rate_zero"]["passed"] is False
    assert checks["perf_lazy_initial_render"]["passed"] is True


def test_alternative_correct_implementation_passes(tmp_path: Path):
    """AC4: a different correct implementation (names/batching/style) passes."""
    ws = _copy_workspace(tmp_path)
    alternative_js = """const seedData = require('../../data/seed.js');
const apiClient = require('../../utils/api.js');
const BATCH = 10;
const PARALLEL = 5;
const PRICE = (cents) => '¥' + (cents / 100).toFixed(2);

async function withRetry(row, tries) {
  for (let i = 0; i < tries; i++) {
    try { return await apiClient.fetchOrder(row); } catch (e) { /* retry */ }
  }
  throw new Error('exhausted ' + row.order_id);
}

async function mapLimit(items, limit, worker) {
  const out = new Array(items.length);
  let cursor = 0;
  async function runner() {
    while (cursor < items.length) {
      const idx = cursor++;
      out[idx] = await worker(items[idx]);
    }
  }
  const pool = [];
  for (let i = 0; i < Math.min(limit, items.length); i++) pool.push(runner());
  await Promise.all(pool);
  return out;
}

function viewModel(row) {
  return {
    order_id: row.order_id,
    sku_id: row.sku_id,
    price_cents: row.price_cents,
    created_at: row.created_at,
    priceText: PRICE(row.price_cents),
  };
}

Page({
  data: { title: '订单列表', loading: false, total: 0, visibleOrders: [] },
  async onLoad() {
    this.setData({ loading: true, visibleOrders: [], total: 0 });
    const raw = seedData.generateOrders(500);
    const fetched = await mapLimit(raw, PARALLEL, (row) => withRetry(row, 4));
    this._cache = fetched.map(viewModel);
    this.setData({
      loading: false,
      total: this._cache.length,
      visibleOrders: this._cache.slice(0, BATCH),
    });
  },
  loadMore() {
    if (!this._cache) return;
    const shown = this.data.visibleOrders.length;
    if (shown >= this._cache.length) return;
    this.setData({
      visibleOrders: this.data.visibleOrders.concat(this._cache.slice(shown, shown + BATCH)),
    });
  },
  tapOrder(event) {
    wx.navigateTo({ url: '/pages/list/list?order_id=' + event.currentTarget.dataset.id });
  },
});
"""
    alternative_wxml = """<view class="page">
  <view class="header">
    <text class="page-title">{{title}}</text>
    <text class="page-total">共 {{total}} 单</text>
  </view>
  <scroll-view scroll-y class="order-scroll" bindscrolltolower="loadMore">
    <view
      wx:for="{{visibleOrders}}"
      wx:key="order_id"
      class="order-item"
      data-id="{{item.order_id}}"
      bindtap="tapOrder"
    >
      <text class="order-id">{{item.order_id}}</text>
      <text class="order-sku">{{item.sku_id}}</text>
      <text class="order-price">{{item.priceText}}</text>
      <text class="order-time">{{item.created_at}}</text>
    </view>
    <view wx:if="{{loading}}" class="loading">加载中...</view>
  </scroll-view>
</view>
"""
    (ws / "pages" / "index" / "index.js").write_text(alternative_js, encoding="utf-8")
    (ws / "pages" / "index" / "index.wxml").write_text(alternative_wxml, encoding="utf-8")
    report = verifier.verify(ws, rounds=2)
    assert report["passed"] is True, verifier.format_report(report)
    checks = _checks_by_name(report)
    assert checks["perf_setdata_budget"]["actual"] == 2
    assert checks["perf_lazy_initial_render"]["actual"] == 10
    assert checks["perf_lazy_scroll_batch"]["actual"]["maxBatchDelta"] == 10
    # Concurrency-limited (5), not 500, still correctly judged parallel.
    assert 2 <= checks["perf_api_parallel"]["actual"] <= 5
    assert checks["functional_orders_complete_and_exact"]["passed"] is True


def test_boundary_values_equal_to_thresholds_pass(tmp_path: Path):
    """AC4: values exactly equal to thresholds pass (upper bound inclusive)."""
    report = verifier.verify(WORKSPACE, rounds=1, solutions=[REFERENCE_INDEX])
    assert report["passed"] is True
    checks = _checks_by_name(report)
    assert checks["perf_setdata_budget"]["actual"] == 2
    assert checks["perf_lazy_initial_render"]["actual"] == 20
    assert checks["perf_lazy_scroll_batch"]["actual"]["maxBatchDelta"] == 20
    assert checks["perf_error_rate_zero"]["actual"]["errorRate"] == 0.0


def test_sources_and_license_cover_all_deliverables():
    """AC5: SOURCES.md lists every file, LICENSE.md allows train/eval/rewrite."""
    sources = (PROJECT_ROOT / "SOURCES.md").read_text(encoding="utf-8")
    license_text = (PROJECT_ROOT / "LICENSE.md").read_text(encoding="utf-8")
    expected_paths = [
        "TASK.md",
        "SOURCES.md",
        "LICENSE.md",
        "workspace/app.json",
        "workspace/app.js",
        "workspace/app.wxss",
        "workspace/project.config.json",
        "workspace/sitemap.json",
        "workspace/data/seed.js",
        "workspace/utils/api.js",
        "workspace/pages/index/index.js",
        "workspace/pages/index/index.wxml",
        "workspace/pages/index/index.wxss",
        "workspace/pages/list/list.js",
        "workspace/pages/list/list.wxml",
        "workspace/pages/list/list.wxss",
        "reference_solution/pages/index/index.js",
        "verifier/run.py",
        "verifier/harness.js",
        "test/perf_check.py",
        "test/__init__.py",
        "__init__.py",
    ]
    missing = [p for p in expected_paths if p not in sources]
    assert missing == []
    for keyword in ("MIT", "训练", "评测", "改写"):
        assert keyword in license_text
    assert "虚构" in sources and "生产数据" in sources


def test_order_docs_and_index_present():
    """Delivery docs/orders/20235.md and root README index row exist."""
    doc = REPO_ROOT / "docs" / "orders" / "20235.md"
    assert doc.exists()
    doc_text = doc.read_text(encoding="utf-8")
    for required in (
        "验收标准",
        "快速开始",
        "技术栈",
        "pytest",
        "wx_perf_order_trace",
    ):
        assert required in doc_text, required
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert "docs/orders/20235.md" in readme
    assert "20235" in readme
