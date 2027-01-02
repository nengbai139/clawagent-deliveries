import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawn, spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..', '..');
const WORKSPACE = path.join(ROOT, 'workspace');
const REFERENCE = path.join(ROOT, 'reference');
const VERIFIER = path.join(ROOT, 'verifier');

const VERIFY_CHECK_NAMES = [
  'migrations_up_from_empty_db',
  'migrations_down_removes_schema_and_reup',
  'products_list_correctness',
  'product_detail_correctness',
  'api_regression_contracts',
  'products_list_p95_under_threshold',
  'products_detail_p95_under_threshold',
  'load_error_rate_zero'
];

function run(cmd, args, opts = {}) {
  const res = spawnSync(cmd, args, {
    cwd: opts.cwd ?? ROOT,
    env: { ...process.env, ...(opts.env ?? {}) },
    encoding: 'utf8',
    maxBuffer: 64 * 1024 * 1024,
    timeout: opts.timeout ?? 420000
  });
  if (res.error) throw res.error;
  return res;
}

function parseResults(stdout) {
  return stdout
    .split('\n')
    .filter((line) => line.startsWith('[PASS] ') || line.startsWith('[FAIL] '));
}

function makeTempDb(tmpDir, projectDir, name, seed = 20328) {
  const dbPath = path.join(tmpDir, name);
  const migrate = run(process.execPath, ['scripts/migrate.mjs', 'up', '--db', dbPath], {
    cwd: projectDir
  });
  assert.equal(migrate.status, 0, `migrate failed: ${migrate.stderr}`);
  const seedRes = run(
    process.execPath,
    [
      'scripts/seed.mjs',
      '--db',
      dbPath,
      '--products',
      '200',
      '--orders',
      '500',
      '--items-per-order',
      '50',
      '--seed',
      String(seed)
    ],
    { cwd: projectDir }
  );
  assert.equal(seedRes.status, 0, `seed failed: ${seedRes.stderr}`);
  return dbPath;
}

function startServer(command, args, cwd, env) {
  let log = '';
  const child = spawn(command, args, {
    cwd,
    env: { ...process.env, ...env },
    detached: true,
    stdio: ['ignore', 'pipe', 'pipe']
  });
  child.stdout.on('data', (chunk) => {
    log += chunk.toString();
  });
  child.stderr.on('data', (chunk) => {
    log += chunk.toString();
  });
  const api = {
    child,
    getLog: () => log,
    async stop() {
      if (child.exitCode !== null) return;
      try {
        process.kill(-child.pid, 'SIGTERM');
      } catch {
        // already gone
      }
      await new Promise((resolve) => {
        const timer = setTimeout(() => {
          try {
            process.kill(-child.pid, 'SIGKILL');
          } catch {
            // already gone
          }
          resolve();
        }, 2500);
        child.once('exit', () => {
          clearTimeout(timer);
          resolve();
        });
      });
    }
  };
  return api;
}

async function waitForHealth(baseUrl, server) {
  const deadline = Date.now() + 30000;
  while (Date.now() < deadline) {
    if (server.child.exitCode !== null) {
      throw new Error(`server exited early (code ${server.child.exitCode}): ${server.getLog()}`);
    }
    try {
      const res = await fetch(`${baseUrl}/api/health`);
      if (res.ok) return;
    } catch {
      // not ready yet
    }
    await new Promise((resolve) => setTimeout(resolve, 150));
  }
  throw new Error(`server did not become ready: ${server.getLog()}`);
}

async function fetchJson(url) {
  const res = await fetch(url);
  const text = await res.text();
  return { status: res.status, text, body: JSON.parse(text) };
}

function copyReferenceWithFixture(tmpDir, label, fixtureFile) {
  const dest = path.join(tmpDir, label);
  fs.mkdirSync(dest, { recursive: true });
  for (const entry of fs.readdirSync(REFERENCE)) {
    if (['node_modules', 'build', '.svelte-kit', 'data'].includes(entry)) continue;
    fs.cpSync(path.join(REFERENCE, entry), path.join(dest, entry), { recursive: true });
  }
  fs.symlinkSync(path.join(REFERENCE, 'node_modules'), path.join(dest, 'node_modules'), 'dir');
  fs.copyFileSync(
    path.join(__dirname, 'fixtures', fixtureFile),
    path.join(dest, 'src', 'lib', 'db', 'queries.ts')
  );
  return dest;
}

test('test_ac1_task_statement_and_four_artifacts', () => {
  const requiredFiles = [
    'workspace/README.md',
    'workspace/package.json',
    'workspace/src/lib/db/queries.ts',
    'workspace/migrations/001_initial.up.sql',
    'workspace/migrations/001_initial.down.sql',
    'reference/README.md',
    'reference/package.json',
    'reference/src/lib/db/queries.ts',
    'reference/migrations/001_initial.up.sql',
    'reference/migrations/001_initial.down.sql',
    'verifier/verify.sh',
    'verifier/lib/http_checks.mjs',
    'verifier/lib/mig_probe.mjs',
    'SOURCES.md',
    'LICENSE.md'
  ];
  for (const rel of requiredFiles) {
    assert.ok(fs.existsSync(path.join(ROOT, rel)), `missing artifact: ${rel}`);
  }

  const statement = fs.readFileSync(path.join(WORKSPACE, 'README.md'), 'utf8');
  for (const entry of [
    'GET /api/v1/products',
    'GET /api/v1/products/{id}',
    'src/lib/db/queries.ts',
    'migrations/'
  ]) {
    assert.ok(statement.includes(entry), `task statement missing entry: ${entry}`);
  }
  assert.ok(statement.includes('通过判据'), 'task statement missing pass criteria');
  assert.ok(statement.includes('4391'), 'task statement missing verifier port');

  const verifySh = fs.readFileSync(path.join(VERIFIER, 'verify.sh'), 'utf8');
  const httpChecks = fs.readFileSync(path.join(VERIFIER, 'lib', 'http_checks.mjs'), 'utf8');
  const combinedVerifier = `${verifySh}\n${httpChecks}`;
  for (const name of VERIFY_CHECK_NAMES) {
    assert.ok(combinedVerifier.includes(name), `verifier missing check: ${name}`);
  }
});

test('test_ac1_workspace_has_four_reproducible_defects', () => {
  const wsQueries = fs.readFileSync(path.join(WORKSPACE, 'src/lib/db/queries.ts'), 'utf8');
  assert.ok(wsQueries.includes('products.map'), 'workspace listProducts should loop per product');
  assert.ok(
    wsQueries.includes('orderCountSql') && wsQueries.includes('salesSql'),
    'workspace listProducts should run per-product N+1 stats queries'
  );
  assert.ok(
    wsQueries.includes('itemRows.map') && wsQueries.includes('SELECT sku, name FROM products WHERE id = ?'),
    'workspace getProductById should query products per order line'
  );
  assert.ok(!wsQueries.includes('cache'), 'workspace queries should not have a cache');

  const wsConfig = fs.readFileSync(path.join(WORKSPACE, 'src/lib/db/config.ts'), 'utf8');
  assert.ok(!wsConfig.includes('PRODUCT_CACHE_TTL_MS'), 'workspace config should not have cache TTL');

  const wsUp = fs.readFileSync(path.join(WORKSPACE, 'migrations/001_initial.up.sql'), 'utf8');
  assert.ok(!/CREATE\s+INDEX/i.test(wsUp), 'workspace migration up should omit indexes');
  const wsDown = fs.readFileSync(path.join(WORKSPACE, 'migrations/001_initial.down.sql'), 'utf8');
  assert.ok(!/DROP\s+TABLE/i.test(wsDown), 'workspace migration down should be a no-op');
});

test('test_ac1_reference_solution_fixes_all_four_defects', () => {
  const refQueries = fs.readFileSync(path.join(REFERENCE, 'src/lib/db/queries.ts'), 'utf8');
  assert.ok(refQueries.includes('LEFT JOIN'), 'reference listProducts should use one aggregate query');
  const refConfig = fs.readFileSync(path.join(REFERENCE, 'src/lib/db/config.ts'), 'utf8');
  assert.ok(refConfig.includes('PRODUCT_CACHE_TTL_MS'), 'reference config should expose cache TTL env');
  assert.ok(refQueries.includes('productCacheTtlMs'), 'reference queries should read cache TTL config');
  assert.ok(refQueries.includes('WHERE order_id IN'), 'reference detail should batch line lookup with IN');
  assert.ok(refQueries.includes('WHERE id IN'), 'reference detail should batch product lookup with IN');
  assert.ok(
    !refQueries.includes('SELECT sku, name FROM products WHERE id = ?'),
    'reference should not look up products one line at a time'
  );

  const refUp = fs.readFileSync(path.join(REFERENCE, 'migrations/001_initial.up.sql'), 'utf8');
  assert.ok(
    /CREATE INDEX IF NOT EXISTS idx_order_items_product ON order_items\(product_id, order_id\)/.test(refUp),
    'reference migration up missing covering index on order_items(product_id, order_id)'
  );
  const refDown = fs.readFileSync(path.join(REFERENCE, 'migrations/001_initial.down.sql'), 'utf8');
  assert.ok(/DROP TABLE IF EXISTS order_items;[\s\S]*DROP TABLE IF EXISTS orders;[\s\S]*DROP TABLE IF EXISTS products;/.test(refDown), 'reference down should drop tables in reverse order');

  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'order20328-ac1-'));
  try {
    const dbPath = path.join(tmpDir, 'mig.db');
    const up = run(process.execPath, ['scripts/migrate.mjs', 'up', '--db', dbPath], {
      cwd: REFERENCE
    });
    assert.equal(up.status, 0, up.stderr);
    const ready = run(
      process.execPath,
      [
        path.join(VERIFIER, 'lib', 'mig_probe.mjs'),
        '--adapter',
        path.join(REFERENCE, 'src/lib/db/adapter.mjs'),
        '--db',
        dbPath,
        '--command',
        'ready',
        '--tables',
        'products,orders,order_items'
      ],
      { cwd: ROOT }
    );
    assert.equal(ready.status, 0, ready.stderr);

    const down = run(process.execPath, ['scripts/migrate.mjs', 'down', '--db', dbPath], {
      cwd: REFERENCE
    });
    assert.equal(down.status, 0, down.stderr);
    const clean = run(
      process.execPath,
      [
        path.join(VERIFIER, 'lib', 'mig_probe.mjs'),
        '--adapter',
        path.join(REFERENCE, 'src/lib/db/adapter.mjs'),
        '--db',
        dbPath,
        '--command',
        'clean',
        '--tables',
        'products,orders,order_items'
      ],
      { cwd: ROOT }
    );
    assert.equal(clean.status, 0, clean.stderr);
    assert.match(clean.stdout, /tables=\[schema_migrations\]/);

    // The initial workspace's down migration leaves the tables behind.
    const wsDb = path.join(tmpDir, 'ws-mig.db');
    assert.equal(
      run(process.execPath, ['scripts/migrate.mjs', 'up', '--db', wsDb], { cwd: WORKSPACE }).status,
      0
    );
    assert.equal(
      run(process.execPath, ['scripts/migrate.mjs', 'down', '--db', wsDb], { cwd: WORKSPACE }).status,
      0
    );
    const wsProbe = run(
      process.execPath,
      [
        path.join(VERIFIER, 'lib', 'mig_probe.mjs'),
        '--adapter',
        path.join(WORKSPACE, 'src/lib/db/adapter.mjs'),
        '--db',
        wsDb,
        '--command',
        'clean',
        '--tables',
        'products,orders,order_items'
      ],
      { cwd: ROOT }
    );
    assert.notEqual(wsProbe.status, 0, 'workspace down no-op should fail clean probe');
    assert.match(wsProbe.stderr, /tables still present after down/);
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

test(
  'test_ac2_projects_build_and_start_independently',
  { timeout: 300000 },
  async () => {
    const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'order20328-ac2-'));
    let server = null;
    try {
      const dbPath = makeTempDb(tmpDir, REFERENCE, 'env.db');

      // Workspace: build + documented dev server on port 5173.
      const wsBuild = run('npm', ['run', 'build'], { cwd: WORKSPACE });
      assert.equal(wsBuild.status, 0, `workspace build failed: ${wsBuild.stderr}`);
      server = startServer(
        'npm',
        ['run', 'dev', '--', '--host', '127.0.0.1', '--port', '5173'],
        WORKSPACE,
        { DATABASE_PATH: dbPath }
      );
      await waitForHealth('http://127.0.0.1:5173', server);
      const wsListRuns = [];
      for (let i = 0; i < 3; i += 1) {
        const res = await fetchJson('http://127.0.0.1:5173/api/v1/products?page=1&pageSize=5');
        assert.equal(res.status, 200);
        assert.equal(res.body.items.length, 5);
        wsListRuns.push(res.text);
      }
      assert.equal(wsListRuns[0], wsListRuns[1], 'workspace list response should be stable');
      assert.equal(wsListRuns[1], wsListRuns[2], 'workspace list response should be stable');
      const wsHome = await fetch('http://127.0.0.1:5173/');
      assert.equal(wsHome.status, 200);
      assert.ok((await wsHome.text()).includes('Product 0001'));
      await server.stop();
      server = null;

      // Reference: build + node build on port 5173, three identical runs.
      const refBuild = run('npm', ['run', 'build'], { cwd: REFERENCE });
      assert.equal(refBuild.status, 0, `reference build failed: ${refBuild.stderr}`);
      server = startServer(process.execPath, ['build'], REFERENCE, {
        DATABASE_PATH: dbPath,
        PORT: '5173',
        HOST: '127.0.0.1',
        ORIGIN: 'http://127.0.0.1:5173'
      });
      await waitForHealth('http://127.0.0.1:5173', server);
      const refListRuns = [];
      const timings = [];
      for (let i = 0; i < 3; i += 1) {
        const started = process.hrtime.bigint();
        const res = await fetchJson('http://127.0.0.1:5173/api/v1/products?page=1&pageSize=5');
        timings.push(Number(process.hrtime.bigint() - started) / 1e6);
        assert.equal(res.status, 200);
        assert.equal(res.body.items.length, 5);
        refListRuns.push(res.text);
      }
      assert.equal(refListRuns[0], refListRuns[1], 'reference list response should be stable');
      assert.equal(refListRuns[1], refListRuns[2], 'reference list response should be stable');
      const refDetailRuns = [];
      for (let i = 0; i < 3; i += 1) {
        const res = await fetchJson('http://127.0.0.1:5173/api/v1/products/1?recent=2');
        assert.equal(res.status, 200);
        assert.equal(res.body.recentOrders.length, 2);
        refDetailRuns.push(res.text);
      }
      assert.equal(refDetailRuns[0], refDetailRuns[1], 'reference detail response should be stable');
      assert.equal(refDetailRuns[1], refDetailRuns[2], 'reference detail response should be stable');
      timings.sort((a, b) => a - b);
      assert.ok(
        timings[1] <= 200,
        `reference warm list median latency ${timings[1].toFixed(1)}ms exceeds 200ms`
      );
      const refHome = await fetch('http://127.0.0.1:5173/');
      assert.equal(refHome.status, 200);
      assert.ok((await refHome.text()).includes('Product 0001'));
      await server.stop();
      server = null;

      assert.match(wsBuild.stdout, /built in/);
      assert.match(refBuild.stdout, /built in/);
    } finally {
      if (server) await server.stop();
      fs.rmSync(tmpDir, { recursive: true, force: true });
    }
  }
);

test(
  'test_ac3_verifier_independent_and_reference_passes_all_8',
  { timeout: 300000 },
  () => {
    const verifierSource = [
      'verify.sh',
      'lib/http_checks.mjs',
      'lib/mig_probe.mjs'
    ]
      .map((rel) => fs.readFileSync(path.join(VERIFIER, rel), 'utf8'))
      .join('\n');
    assert.ok(
      !verifierSource.includes('queries.ts'),
      'verifier must not import or inspect implementation queries.ts'
    );
    assert.ok(
      !verifierSource.includes('CREATE INDEX'),
      'verifier must not assert index existence; it checks HTTP/DB behavior and latency'
    );
    assert.ok(verifierSource.includes('/api/v1/products'), 'verifier must exercise HTTP API');
    assert.ok(verifierSource.includes('ORDER BY p.price_cents DESC'), 'verifier computes expected rows from DB');

    const res = run('bash', [path.join(VERIFIER, 'verify.sh'), REFERENCE], { cwd: ROOT });
    const lines = parseResults(res.stdout);
    assert.equal(res.status, 0, `verifier failed on reference:\n${res.stdout}\n${res.stderr}`);
    assert.equal(lines.length, 8, `expected 8 check results, got ${lines.length}:\n${res.stdout}`);
    assert.ok(lines.every((line) => line.startsWith('[PASS] ')), `non-PASS lines:\n${lines.join('\n')}`);
    for (const name of VERIFY_CHECK_NAMES) {
      assert.ok(
        lines.some((line) => line.includes(`${name}:`)),
        `missing result for ${name}`
      );
    }
    assert.match(res.stdout, /8 passed, 0 failed/);
    assert.match(res.stdout, /products_list_p95_under_threshold: median_p95=\d+(\.\d+)?ms threshold=200ms/);
    assert.match(res.stdout, /requests=500/);
  }
);

test(
  'test_ac4_initial_workspace_fails_verifier',
  { timeout: 420000 },
  () => {
    const res = run('bash', [path.join(VERIFIER, 'verify.sh'), WORKSPACE], { cwd: ROOT });
    const lines = parseResults(res.stdout);
    assert.notEqual(res.status, 0, 'verifier must fail on the initial workspace');
    assert.equal(lines.length, 8, `expected 8 check results, got ${lines.length}:\n${res.stdout}`);
    const failedNames = lines
      .filter((line) => line.startsWith('[FAIL] '))
      .map((line) => line.slice('[FAIL] '.length).split(':')[0]);
    const passedNames = lines
      .filter((line) => line.startsWith('[PASS] '))
      .map((line) => line.slice('[PASS] '.length).split(':')[0]);
    assert.ok(
      failedNames.includes('migrations_down_removes_schema_and_reup'),
      `expected down migration failure, got: ${lines.join('\n')}`
    );
    assert.ok(
      failedNames.includes('products_list_p95_under_threshold'),
      `expected list P95 failure, got: ${lines.join('\n')}`
    );
    assert.ok(
      passedNames.includes('products_list_correctness'),
      'initial workspace should still be functionally correct'
    );
    assert.ok(
      passedNames.includes('product_detail_correctness'),
      'initial workspace should still be functionally correct'
    );
    assert.match(res.stdout, /6 passed, 2 failed/);
    assert.match(res.stdout, /products_list_p95_under_threshold: .*threshold=200ms/);
  }
);

test(
  'test_ac4_alternative_correct_implementation_passes',
  { timeout: 300000 },
  () => {
    const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'order20328-alt-'));
    try {
      const altDir = copyReferenceWithFixture(tmpDir, 'alt', 'alternative_queries.ts');
      const res = run('bash', [path.join(VERIFIER, 'verify.sh'), altDir], { cwd: ROOT });
      const lines = parseResults(res.stdout);
      assert.equal(res.status, 0, `verifier rejected alternative correct impl:\n${res.stdout}\n${res.stderr}`);
      assert.equal(lines.length, 8, `expected 8 results:\n${res.stdout}`);
      assert.ok(lines.every((line) => line.startsWith('[PASS] ')), lines.join('\n'));
      assert.match(res.stdout, /8 passed, 0 failed/);
    } finally {
      fs.rmSync(tmpDir, { recursive: true, force: true });
    }
  }
);

test(
  'test_ac4_gaming_implementation_is_rejected',
  { timeout: 300000 },
  () => {
    const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'order20328-gaming-'));
    try {
      const gamingDir = copyReferenceWithFixture(tmpDir, 'gaming', 'gaming_queries.ts');
      const res = run('bash', [path.join(VERIFIER, 'verify.sh'), gamingDir], { cwd: ROOT });
      const lines = parseResults(res.stdout);
      assert.notEqual(res.status, 0, 'verifier must reject a hardcoded/gaming listProducts');
      assert.equal(lines.length, 8, `expected 8 results:\n${res.stdout}`);
      assert.ok(
        lines.some((line) => line.startsWith('[FAIL] products_list_correctness:')),
        `expected products_list_correctness failure:\n${res.stdout}`
      );
      assert.doesNotMatch(res.stdout, /8 passed, 0 failed/);
    } finally {
      fs.rmSync(tmpDir, { recursive: true, force: true });
    }
  }
);

test('test_ac5_sources_and_license_complete', () => {
  const sources = fs.readFileSync(path.join(ROOT, 'SOURCES.md'), 'utf8');
  const license = fs.readFileSync(path.join(ROOT, 'LICENSE.md'), 'utf8');

  for (const needle of [
    'workspace/README.md',
    'workspace/src/lib/db/queries.ts',
    'workspace/migrations/001_initial.up.sql',
    'reference/src/lib/db/queries.ts',
    'reference/migrations/001_initial.down.sql',
    'verifier/verify.sh',
    'tests/order20328/acceptance.test.mjs'
  ]) {
    assert.ok(sources.includes(needle), `SOURCES.md missing: ${needle}`);
  }
  for (const pkg of [
    '@sveltejs/kit',
    'svelte',
    'vite',
    'sql.js',
    'better-sqlite3',
    'typescript'
  ]) {
    assert.ok(sources.includes(pkg), `SOURCES.md missing dependency: ${pkg}`);
  }
  assert.ok(/虚构|fictional/i.test(sources), 'SOURCES.md must state data is fictional');
  assert.ok(sources.includes('AI 模型训练'), 'SOURCES.md must mention AI training authorization');

  assert.ok(license.includes('MIT License'), 'LICENSE.md must be MIT');
  assert.ok(license.includes('AI model training'), 'LICENSE.md must allow AI training');
  assert.ok(license.includes('rewriting'), 'LICENSE.md must allow rewriting');

  // No credentials or real-looking private keys in deliverable trees.
  const scanRoots = [WORKSPACE, REFERENCE, VERIFIER, __dirname];
  const secretPatterns = [
    /AKIA[0-9A-Z]{16}/,
    /sk-[A-Za-z0-9]{20,}/,
    /-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----/
  ];
  for (const root of scanRoots) {
    const stack = [root];
    while (stack.length > 0) {
      const current = stack.pop();
      for (const entry of fs.readdirSync(current, { withFileTypes: true })) {
        if (['node_modules', 'build', '.svelte-kit', 'data'].includes(entry.name)) continue;
        const full = path.join(current, entry.name);
        if (entry.isDirectory()) {
          stack.push(full);
        } else if (/\.(ts|js|mjs|json|md|sql|svelte|html|sh)$/.test(entry.name)) {
          const text = fs.readFileSync(full, 'utf8');
          for (const pattern of secretPatterns) {
            assert.ok(!pattern.test(text), `possible credential in ${path.relative(ROOT, full)}`);
          }
        }
      }
    }
  }
  const seedSource = fs.readFileSync(path.join(WORKSPACE, 'scripts/seed.mjs'), 'utf8');
  assert.ok(seedSource.includes('mulberry32'), 'seed must be deterministic pseudo-random');
  assert.ok(seedSource.includes('Fictional'), 'seed data must be marked fictional');
});

test('test_config_externalized_no_hardcode', () => {
  const res = run(process.execPath, [path.join(__dirname, 'config_audit.mjs')], { cwd: ROOT });
  assert.equal(res.status, 0, `config audit failed:\n${res.stdout}\n${res.stderr}`);
  const report = JSON.parse(res.stdout);
  assert.equal(report.ok, true);
  assert.equal(report.projects.length, 2);
  for (const project of report.projects) {
    assert.equal(project.envReadsOutsideConfig.length, 0, `${project.project} reads env outside config`);
    assert.equal(project.forbiddenLiterals.length, 0, `${project.project} has hardcoded literals`);
    assert.equal(project.missingEnv.length, 0, `${project.project} missing env config`);
  }
  assert.equal(report.missingVerifierOverrides.length, 0);
  assert.ok(report.projects.every((project) => project.parsedFiles >= 10));
  assert.ok(report.projects.every((project) => project.numericLiteralNodes > 0));
});

test('test_delivery_doc_and_root_index', () => {
  const docPath = path.join(ROOT, 'docs/orders/20328.md');
  assert.ok(fs.existsSync(docPath), 'docs/orders/20328.md is missing');
  const doc = fs.readFileSync(docPath, 'utf8');
  for (const section of ['技术栈', '快速开始', '验收标准逐条对应', '参数', '4391', '5173', '200ms']) {
    assert.ok(doc.includes(section), `delivery doc missing: ${section}`);
  }
  assert.ok(doc.includes('| 验收标准 | 测试文件/函数全名 |'), 'delivery doc missing criteria↔test table header');
  for (const name of [
    'test_ac1_task_statement_and_four_artifacts',
    'test_ac2_projects_build_and_start_independently',
    'test_ac3_verifier_independent_and_reference_passes_all_8',
    'test_ac4_initial_workspace_fails_verifier',
    'test_ac5_sources_and_license_complete'
  ]) {
    assert.ok(doc.includes(name), `delivery doc missing test mapping: ${name}`);
  }

  const rootReadme = fs.readFileSync(path.join(ROOT, 'README.md'), 'utf8');
  assert.ok(rootReadme.includes('`order-20328`'), 'root README index missing order-20328 row');
  assert.ok(rootReadme.includes('[docs/orders/20328.md](docs/orders/20328.md)'), 'root README index missing link');
});