import path from 'node:path';
import { pathToFileURL } from 'node:url';

function parseArgs(argv) {
  const args = {
    baseUrl: 'http://127.0.0.1:4391',
    db: null,
    targetDir: process.cwd(),
    threshold: 200,
    rounds: 5,
    requests: 100
  };
  for (let i = 0; i < argv.length; i += 1) {
    const token = argv[i];
    const next = () => argv[++i];
    if (token === '--base-url') args.baseUrl = next();
    else if (token === '--db') args.db = next();
    else if (token === '--target-dir') args.targetDir = next();
    else if (token === '--threshold') args.threshold = Number(next());
    else if (token === '--rounds') args.rounds = Number(next());
    else if (token === '--requests') args.requests = Number(next());
    else throw new Error(`unknown argument: ${token}`);
  }
  if (!args.db) throw new Error('--db is required');
  return args;
}

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

function eq(actual, expected, label) {
  if (actual !== expected) {
    throw new Error(`${label}: expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}`);
  }
}

function eqItems(actualItems, expectedRows, fields, label) {
  eq(actualItems.length, expectedRows.length, `${label} length`);
  for (let i = 0; i < expectedRows.length; i += 1) {
    for (const [apiKey, dbKey] of fields) {
      eq(actualItems[i][apiKey], expectedRows[i][dbKey], `${label}[${i}].${apiKey}`);
    }
  }
}

const LIST_FIELDS = [
  ['id', 'id'],
  ['sku', 'sku'],
  ['name', 'name'],
  ['category', 'category'],
  ['priceCents', 'price_cents'],
  ['stock', 'stock'],
  ['orderCount', 'order_count'],
  ['unitsSold', 'units_sold'],
  ['revenueCents', 'revenue_cents']
];

const AGG_SQL = `
  SELECT p.id, p.sku, p.name, p.category, p.price_cents, p.stock,
         COALESCE(s.order_count, 0) AS order_count,
         COALESCE(s.units_sold, 0) AS units_sold,
         COALESCE(s.revenue_cents, 0) AS revenue_cents
  FROM products p
  LEFT JOIN (
    SELECT product_id,
           COUNT(DISTINCT order_id) AS order_count,
           SUM(quantity) AS units_sold,
           SUM(quantity * unit_price_cents) AS revenue_cents
    FROM order_items
    GROUP BY product_id
  ) s ON s.product_id = p.id
`;

function percentile95(sortedMs) {
  const index = Math.max(0, Math.ceil(0.95 * sortedMs.length) - 1);
  return sortedMs[index];
}

function median(values) {
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 === 0 ? (sorted[mid - 1] + sorted[mid]) / 2 : sorted[mid];
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const adapterUrl = pathToFileURL(path.resolve(args.targetDir, 'src/lib/db/adapter.mjs')).href;
  const { openDatabase } = await import(adapterUrl);
  const db = await openDatabase(args.db, { writable: false });

  const baseUrl = args.baseUrl.replace(/\/$/, '');
  const loadStats = { list: { total: 0, errors: 0 }, detail: { total: 0, errors: 0 }, burst: { total: 0, errors: 0 } };
  let detailProductId = 1;

  async function httpGet(pathname, options = {}) {
    const res = await fetch(`${baseUrl}${pathname}`, {
      headers: { accept: options.accept ?? 'application/json' }
    });
    const text = await res.text();
    let body = null;
    try {
      body = JSON.parse(text);
    } catch {
      body = null;
    }
    if (options.expectStatus !== undefined) {
      eq(res.status, options.expectStatus, `GET ${pathname} status`);
    }
    return { status: res.status, headers: res.headers, text, body };
  }

  async function check(name, fn) {
    try {
      const detail = await fn();
      console.log(`[PASS] ${name}: ${detail}`);
    } catch (err) {
      console.log(`[FAIL] ${name}: ${err?.message || String(err)}`);
    }
  }

  // 3. products list correctness
  await check('products_list_correctness', async () => {
    const firstPage = await httpGet('/api/v1/products?page=1&pageSize=20', { expectStatus: 200 });
    assert(firstPage.body, 'list response is not JSON');
    eq(firstPage.body.page, 1, 'page');
    eq(firstPage.body.pageSize, 20, 'pageSize');
    eq(firstPage.body.total, 200, 'total');
    eq(firstPage.body.totalPages, 10, 'totalPages');
    const expectedFirst = db.all(`${AGG_SQL} ORDER BY p.id ASC LIMIT 20`);
    eqItems(firstPage.body.items, expectedFirst, LIST_FIELDS, 'page1 items');

    const category = db.get('SELECT category FROM products WHERE id = 1').category;
    const expectedCategory = db.all(
      `${AGG_SQL} WHERE p.category = ? ORDER BY p.id ASC LIMIT 100`,
      [category]
    );
    const categoryTotal = db.get('SELECT COUNT(*) AS n FROM products WHERE category = ?', [category]).n;
    const categoryRes = await httpGet(
      `/api/v1/products?category=${encodeURIComponent(category)}&page=1&pageSize=100`,
      { expectStatus: 200 }
    );
    eq(categoryRes.body.total, categoryTotal, 'category total');
    eqItems(categoryRes.body.items, expectedCategory, LIST_FIELDS, 'category items');

    const expectedLastPage = db.all(`${AGG_SQL} ORDER BY p.id ASC LIMIT 20 OFFSET 180`);
    const lastPage = await httpGet('/api/v1/products?page=10&pageSize=20', { expectStatus: 200 });
    eqItems(lastPage.body.items, expectedLastPage, LIST_FIELDS, 'page10 items');

    const expectedPriceDesc = db.all(
      `${AGG_SQL} ORDER BY p.price_cents DESC, p.id ASC LIMIT 10`
    );
    const priceDesc = await httpGet('/api/v1/products?sort=price_desc&page=1&pageSize=10', {
      expectStatus: 200
    });
    eqItems(priceDesc.body.items, expectedPriceDesc, LIST_FIELDS, 'price_desc items');

    const expectedName = db.all(`${AGG_SQL} ORDER BY p.name ASC, p.id ASC LIMIT 10`);
    const byName = await httpGet('/api/v1/products?sort=name&page=1&pageSize=10', {
      expectStatus: 200
    });
    eqItems(byName.body.items, expectedName, LIST_FIELDS, 'name-sorted items');

    return `total=200 page1=20 category(${category})=${categoryTotal} page10=20 price_desc=10 name=10 all_fields_match`;
  });

  // 4. product detail correctness
  await check('product_detail_correctness', async () => {
    const idRow = db.get(
      `SELECT product_id AS id FROM order_items
       GROUP BY product_id ORDER BY COUNT(*) DESC, product_id ASC LIMIT 1`
    );
    detailProductId = idRow.id;
    const expectedProduct = db.get('SELECT * FROM products WHERE id = ?', [detailProductId]);
    const expectedStats = db.get(
      `SELECT COUNT(DISTINCT order_id) AS order_count,
              COALESCE(SUM(quantity), 0) AS units_sold,
              COALESCE(SUM(quantity * unit_price_cents), 0) AS revenue_cents
       FROM order_items WHERE product_id = ?`,
      [detailProductId]
    );
    const expectedOrders = db.all(
      `SELECT DISTINCT o.id, o.order_no, o.customer, o.status, o.created_at
       FROM orders o JOIN order_items oi ON oi.order_id = o.id
       WHERE oi.product_id = ?
       ORDER BY o.created_at DESC, o.id DESC
       LIMIT 5`,
      [detailProductId]
    );
    const res = await httpGet(`/api/v1/products/${detailProductId}?recent=5`, { expectStatus: 200 });
    const body = res.body;
    assert(body, 'detail response is not JSON');
    eq(body.id, expectedProduct.id, 'detail id');
    eq(body.sku, expectedProduct.sku, 'detail sku');
    eq(body.name, expectedProduct.name, 'detail name');
    eq(body.category, expectedProduct.category, 'detail category');
    eq(body.priceCents, expectedProduct.price_cents, 'detail priceCents');
    eq(body.stock, expectedProduct.stock, 'detail stock');
    eq(body.description, expectedProduct.description, 'detail description');
    eq(body.createdAt, expectedProduct.created_at, 'detail createdAt');
    eq(body.stats.orderCount, expectedStats.order_count, 'stats.orderCount');
    eq(body.stats.unitsSold, expectedStats.units_sold, 'stats.unitsSold');
    eq(body.stats.revenueCents, expectedStats.revenue_cents, 'stats.revenueCents');
    eq(body.recentOrders.length, expectedOrders.length, 'recentOrders length');
    for (let i = 0; i < expectedOrders.length; i += 1) {
      const actual = body.recentOrders[i];
      const expected = expectedOrders[i];
      eq(actual.id, expected.id, `recentOrders[${i}].id`);
      eq(actual.orderNo, expected.order_no, `recentOrders[${i}].orderNo`);
      eq(actual.customer, expected.customer, `recentOrders[${i}].customer`);
      eq(actual.status, expected.status, `recentOrders[${i}].status`);
      eq(actual.createdAt, expected.created_at, `recentOrders[${i}].createdAt`);
      const expectedLines = db.all(
        `SELECT id, product_id, quantity, unit_price_cents
         FROM order_items WHERE order_id = ? ORDER BY id`,
        [expected.id]
      );
      eq(actual.lines.length, expectedLines.length, `recentOrders[${i}].lines length`);
      for (let j = 0; j < expectedLines.length; j += 1) {
        const line = actual.lines[j];
        const expLine = expectedLines[j];
        eq(line.id, expLine.id, `order[${i}].line[${j}].id`);
        eq(line.productId, expLine.product_id, `order[${i}].line[${j}].productId`);
        eq(line.quantity, expLine.quantity, `order[${i}].line[${j}].quantity`);
        eq(line.unitPriceCents, expLine.unit_price_cents, `order[${i}].line[${j}].unitPriceCents`);
        const lineProduct = db.get('SELECT sku, name FROM products WHERE id = ?', [expLine.product_id]);
        eq(line.productSku, lineProduct.sku, `line[${j}].productSku`);
        eq(line.productName, lineProduct.name, `order[${i}].line[${j}].productName`);
      }
    }
    const missing = await httpGet('/api/v1/products/999999', { expectStatus: 404 });
    eq(missing.body?.error, 'not_found', '404 error body');
    return `id=${detailProductId} recent=${body.recentOrders.length} lines_checked=${body.recentOrders.reduce((n, o) => n + o.lines.length, 0)} stats=${body.stats.orderCount}/${body.stats.unitsSold}/${body.stats.revenueCents} 404=ok`;
  });

  // 5. API regression contracts
  await check('api_regression_contracts', async () => {
    const health = await httpGet('/api/health', { expectStatus: 200 });
    eq(health.body?.status, 'ok', 'health status');

    const home = await httpGet('/', { expectStatus: 200, accept: 'text/html' });
    assert((home.headers.get('content-type') || '').includes('text/html'), 'home content-type');
    assert(home.text.includes('Product 0001'), 'home SSR missing Product 0001');
    assert(home.text.includes('/products/1'), 'home SSR missing detail link');

    const detailPage = await httpGet(`/products/${detailProductId}`, {
      expectStatus: 200,
      accept: 'text/html'
    });
    assert((detailPage.headers.get('content-type') || '').includes('text/html'), 'detail page content-type');
    assert(detailPage.text.includes('Recent orders'), 'detail page SSR missing Recent orders');

    for (const [pathname, error] of [
      ['/api/v1/products?page=0', 'invalid_page'],
      ['/api/v1/products?page=abc', 'invalid_page'],
      ['/api/v1/products?pageSize=0', 'invalid_page_size'],
      ['/api/v1/products?pageSize=101', 'invalid_page_size'],
      ['/api/v1/products?sort=evil', 'invalid_sort'],
      [`/api/v1/products?category=${'x'.repeat(65)}`, 'invalid_category'],
      ['/api/v1/products/abc', 'invalid_id'],
      ['/api/v1/products/0', 'invalid_id'],
      ['/api/v1/products/-1', 'invalid_id'],
      [`/api/v1/products/${detailProductId}?recent=0`, 'invalid_recent'],
      [`/api/v1/products/${detailProductId}?recent=21`, 'invalid_recent'],
      [`/api/v1/products/${detailProductId}?recent=abc`, 'invalid_recent']
    ]) {
      const res = await httpGet(pathname, { expectStatus: 400 });
      eq(res.body?.error, error, `GET ${pathname} error body`);
    }

    const empty = await httpGet('/api/v1/products?category=no-such-category', { expectStatus: 200 });
    eq(empty.body.total, 0, 'empty category total');
    eq(empty.body.items.length, 0, 'empty category items');
    eq(empty.body.totalPages, 0, 'empty category totalPages');

    const listRes = await httpGet('/api/v1/products?page=1&pageSize=1', { expectStatus: 200 });
    const listItem = listRes.body.items[0];
    const detailRes = await httpGet(`/api/v1/products/${listItem.id}?recent=1`, { expectStatus: 200 });
    eq(detailRes.body.priceCents, listItem.priceCents, 'list/detail priceCents consistency');
    eq(detailRes.body.stats.orderCount, listItem.orderCount, 'list/detail orderCount consistency');
    eq(detailRes.body.stats.revenueCents, listItem.revenueCents, 'list/detail revenue consistency');

    return 'health=200 home=200 detail_page=200 invalid_params=12x400 empty_category=0 list_detail_consistent';
  });

  async function measureSeries(pathname, count) {
    const times = [];
    let errors = 0;
    let non2xx = 0;
    for (let i = 0; i < count; i += 1) {
      const started = process.hrtime.bigint();
      try {
        const res = await fetch(`${baseUrl}${pathname}`);
        await res.arrayBuffer();
        if (res.status < 200 || res.status >= 300) non2xx += 1;
      } catch {
        errors += 1;
      }
      const elapsedMs = Number(process.hrtime.bigint() - started) / 1e6;
      times.push(elapsedMs);
    }
    times.sort((a, b) => a - b);
    return { p95: percentile95(times), errors, non2xx, total: count };
  }

  async function runPerfCheck(name, pathname, warmup, statsBucket) {
    await check(name, async () => {
      for (let i = 0; i < warmup; i += 1) {
        try {
          const res = await fetch(`${baseUrl}${pathname}`);
          await res.arrayBuffer();
        } catch {
          // counted in measured rounds if persistent
        }
      }
      const roundP95s = [];
      let total = 0;
      let errors = 0;
      let earlyAbort = null;
      for (let round = 1; round <= args.rounds; round += 1) {
        const measured = await measureSeries(pathname, args.requests);
        roundP95s.push(measured.p95);
        total += measured.total;
        errors += measured.errors + measured.non2xx;
        statsBucket.total += measured.total;
        statsBucket.errors += measured.errors + measured.non2xx;
        if (measured.p95 > args.threshold * 1.5) {
          earlyAbort = `round ${round} p95=${measured.p95.toFixed(1)}ms > 1.5x threshold (${args.threshold}ms)`;
          break;
        }
      }
      const med = median(roundP95s);
      const summary =
        `median_p95=${med.toFixed(1)}ms threshold=${args.threshold}ms ` +
        `round_p95=[${roundP95s.map((v) => v.toFixed(1)).join(',')}] ` +
        `requests=${total} errors=${errors} rounds=${roundP95s.length}/${args.rounds}`;
      if (earlyAbort) throw new Error(`${summary} (early abort: ${earlyAbort})`);
      assert(med <= args.threshold, `${summary}`);
      return summary;
    });
  }

  await runPerfCheck(
    'products_list_p95_under_threshold',
    '/api/v1/products?page=1&pageSize=20',
    10,
    loadStats.list
  );

  await runPerfCheck(
    'products_detail_p95_under_threshold',
    `/api/v1/products/${detailProductId}?recent=5`,
    5,
    loadStats.detail
  );

  // 8. load error rate zero (perf rounds + concurrent burst)
  await check('load_error_rate_zero', async () => {
    const burstTargets = [
      ...Array.from({ length: 10 }, () => '/api/v1/products?page=2&pageSize=20'),
      ...Array.from({ length: 10 }, () => `/api/v1/products/${detailProductId}?recent=5`)
    ];
    const started = process.hrtime.bigint();
    const results = await Promise.all(
      burstTargets.map(async (pathname) => {
        try {
          const res = await fetch(`${baseUrl}${pathname}`);
          await res.arrayBuffer();
          return res.status;
        } catch {
          return 0;
        }
      })
    );
    const burstElapsedMs = Number(process.hrtime.bigint() - started) / 1e6;
    loadStats.burst.total = results.length;
    loadStats.burst.errors = results.filter((s) => s < 200 || s >= 300).length;

    const totalRequests =
      loadStats.list.total + loadStats.detail.total + loadStats.burst.total;
    const totalErrors =
      loadStats.list.errors + loadStats.detail.errors + loadStats.burst.errors;
    const errorRate = totalRequests === 0 ? 1 : totalErrors / totalRequests;
    const detail =
      `requests=${totalRequests} errors=${totalErrors} error_rate=${errorRate.toFixed(4)} ` +
      `list=${loadStats.list.total}/${loadStats.list.errors} ` +
      `detail=${loadStats.detail.total}/${loadStats.detail.errors} ` +
      `burst=${loadStats.burst.total}/${loadStats.burst.errors} ` +
      `burst_elapsed=${burstElapsedMs.toFixed(1)}ms`;
    assert(totalRequests > 0, `no requests measured (${detail})`);
    eq(totalErrors, 0, `non-2xx or failed requests (${detail})`);
    return detail;
  });

  db.close();
}

main().catch((err) => {
  console.error(`[FAIL] http_checks_fatal: ${err?.message || String(err)}`);
  process.exit(1);
});