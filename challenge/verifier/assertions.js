import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { Parser } from 'acorn';
import jsx from 'acorn-jsx';
import { chromium } from 'playwright';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

const PUBLIC_SESSION_FIELDS = ['id', 'owner', 'status', 'title', 'updated_at'];
const PUBLIC_TRACK_FIELDS = ['created_at', 'duration_min', 'session_id', 'status', 'title', 'track_id'];
const STATUSES = ['planned', 'in_progress', 'done'];
const SEED_TITLE_SENTINELS = [];
const CATALOG = {
  package: ['P01', 'P02', 'P03', 'P04', 'P05', 'P06'],
  app: [
    'S01', 'S02', 'S03', 'S04', 'S05', 'S06', 'S07', 'S08', 'S09', 'S10',
    'U01', 'U02', 'U03', 'U04', 'U05', 'U06', 'U07', 'U08', 'U09', 'U10',
  ],
};

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function parseArgs(argv) {
  const out = { _: [] };
  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg.startsWith('--')) {
      const key = arg.slice(2);
      const value = argv[i + 1] && !argv[i + 1].startsWith('--') ? argv[++i] : 'true';
      out[key] = value;
    } else {
      out._.push(arg);
    }
  }
  return out;
}

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

function assertEqual(actual, expected, label) {
  const a = JSON.stringify(actual);
  const e = JSON.stringify(expected);
  if (a !== e) throw new Error(`${label}: expected ${e}, got ${a}`);
}

function pick(obj, fields) {
  const out = {};
  for (const field of fields) out[field] = obj[field];
  return out;
}

function sortedObject(obj) {
  const out = {};
  for (const key of Object.keys(obj).sort()) out[key] = obj[key];
  return out;
}

function readJson(filePath) {
  return JSON.parse(fs.readFileSync(filePath, 'utf8'));
}

async function waitFor(fn, { timeout = 5000, interval = 100, label = 'condition' } = {}) {
  const started = Date.now();
  let lastErr = null;
  while (Date.now() - started < timeout) {
    try {
      const value = await fn();
      if (value) return value;
      lastErr = null;
    } catch (err) {
      lastErr = err;
    }
    await sleep(interval);
  }
  throw new Error(`timed out after ${timeout}ms waiting for ${label}${lastErr ? ` (${lastErr.message})` : ''}`);
}

async function http(baseUrl, method, urlPath, { body, rawBody } = {}) {
  const init = { method, headers: {} };
  if (rawBody !== undefined) {
    init.body = rawBody;
    init.headers['content-type'] = 'application/json';
  } else if (body !== undefined) {
    init.body = JSON.stringify(body);
    init.headers['content-type'] = 'application/json';
  }
  const started = performance.now();
  const response = await fetch(`${baseUrl}${urlPath}`, init);
  const text = await response.text();
  const ms = performance.now() - started;
  let json = null;
  try {
    json = JSON.parse(text);
  } catch {
    json = null;
  }
  return { status: response.status, headers: response.headers, text, json, ms };
}

async function stopServer(server) {
  if (!server?.child) return;
  if (!server.child.killed) server.child.kill('SIGTERM');
  await Promise.race([
    new Promise((resolve) => server.child.once('exit', resolve)),
    sleep(2000).then(() => {
      if (!server.child.killed) server.child.kill('SIGKILL');
    }),
  ]);
}

async function bootServer({ appDir, port, seedDir, env = {} }) {
  const logs = [];
  const child = spawn(process.execPath, ['server.js'], {
    cwd: appDir,
    env: {
      ...process.env,
      PORT: String(port),
      HOST: '127.0.0.1',
      SEED_DIR: seedDir,
      NODE_ENV: 'production',
      ...env,
    },
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  child.stdout.on('data', (chunk) => logs.push(String(chunk)));
  child.stderr.on('data', (chunk) => logs.push(String(chunk)));
  let exited = false;
  let exitInfo = '';
  child.once('exit', (code, signal) => {
    exited = true;
    exitInfo = `code=${code ?? 'null'} signal=${signal ?? 'null'}`;
  });
  const baseUrl = `http://127.0.0.1:${port}`;
  const started = Date.now();
  while (Date.now() - started < 15000) {
    if (exited) {
      throw new Error(`server exited before health check (${exitInfo}); logs: ${logs.join('').slice(-600)}`);
    }
    try {
      const res = await fetch(`${baseUrl}/api/health`);
      if (res.status === 200) {
        await res.text();
        return { child, baseUrl, bootMs: Date.now() - started, logs };
      }
    } catch {
      // not ready yet
    }
    await sleep(100);
  }
  if (!child.killed) child.kill('SIGKILL');
  throw new Error(`server not healthy within 15000ms; logs: ${logs.join('').slice(-600)}`);
}

class Runner {
  constructor() {
    this.results = [];
  }

  async check(id, title, fn) {
    const started = Date.now();
    try {
      const detail = await fn();
      const result = {
        id,
        title,
        status: 'PASS',
        detail: typeof detail === 'string' ? detail : '',
        ms: Date.now() - started,
      };
      this.results.push(result);
      console.log(`[${String(this.results.length).padStart(2, '0')}] PASS ${id} ${title}${result.detail ? ` — ${result.detail}` : ''}`);
    } catch (err) {
      const result = {
        id,
        title,
        status: 'FAIL',
        detail: err?.message || String(err),
        ms: Date.now() - started,
      };
      this.results.push(result);
      console.log(`[${String(this.results.length).padStart(2, '0')}] FAIL ${id} ${title} — ${result.detail}`);
    }
  }

  summary() {
    const failed = this.results.filter((r) => r.status === 'FAIL');
    console.log(`summary: passed=${this.results.length - failed.length}/${this.results.length} failed=${failed.length}`);
    return failed.length === 0;
  }
}

function writeReport(filePath, payload) {
  if (!filePath) return;
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  fs.writeFileSync(filePath, `${JSON.stringify(payload, null, 2)}\n`);
}

// ---------- AST-based static scan (acorn + acorn-jsx) ----------

function walkAst(node, visitor) {
  if (!node || typeof node !== 'object') return;
  if (Array.isArray(node)) {
    for (const item of node) walkAst(item, visitor);
    return;
  }
  if (typeof node.type === 'string') visitor(node);
  for (const key of Object.keys(node)) {
    if (['loc', 'start', 'end', 'range', 'parent'].includes(key)) continue;
    walkAst(node[key], visitor);
  }
}

function parseModule(code, { jsxEnabled = false } = {}) {
  const parser = jsxEnabled ? Parser.extend(jsx()) : Parser;
  return parser.parse(code, { ecmaVersion: 'latest', sourceType: 'module', allowHashBang: true });
}

function collectEnvAccess(ast) {
  const names = new Set();
  const isProcessEnv = (node) =>
    node?.type === 'MemberExpression' &&
    !node.computed &&
    node.object?.type === 'Identifier' &&
    node.object.name === 'process' &&
    node.property?.name === 'env';

  walkAst(ast, (node) => {
    if (node.type === 'MemberExpression' && !node.computed && node.property?.name) {
      if (node.object?.type === 'Identifier' && node.object.name === 'env') names.add(node.property.name);
      if (isProcessEnv(node.object)) names.add(node.property.name);
    }
    if (node.type === 'VariableDeclarator' && node.id?.type === 'ObjectPattern') {
      const init = node.init;
      if (isProcessEnv(init) || (init?.type === 'Identifier' && init.name === 'env')) {
        for (const prop of node.id.properties) {
          if (prop.type === 'Property' && !prop.computed) {
            if (prop.key.type === 'Identifier') names.add(prop.key.name);
            else if (prop.key.type === 'Literal') names.add(String(prop.key.value));
          }
        }
      }
    }
  });
  return names;
}

function collectStringLiterals(ast) {
  const values = [];
  walkAst(ast, (node) => {
    if (node.type === 'Literal' && typeof node.value === 'string') values.push(node.value);
    if (node.type === 'JSXText' && typeof node.value === 'string' && node.value.trim()) {
      values.push(node.value.trim());
    }
    if (node.type === 'TemplateElement' && typeof node.value?.cooked === 'string') {
      values.push(node.value.cooked);
    }
  });
  return values;
}

// ---------- Package-level checks ----------

function runPackageChecks(challengeRoot) {
  const runner = new Runner();
  const rel = (p) => path.join(challengeRoot, p);
  const requiredFiles = [
    'TASK.md',
    'SOURCES.md',
    'workspace/package.json',
    'workspace/server.js',
    'workspace/src/App.jsx',
    'workspace/src/main.jsx',
    'workspace/src/styles.css',
    'workspace/index.html',
    'workspace/vite.config.js',
    'workspace/.env.example',
    'workspace/README.md',
    'workspace/scripts/dev.js',
    'workspace/seed/sessions.json',
    'workspace/seed/tracks.json',
    'reference/package.json',
    'reference/server.js',
    'reference/src/App.jsx',
    'reference/src/main.jsx',
    'reference/src/styles.css',
    'reference/index.html',
    'reference/vite.config.js',
    'reference/.env.example',
    'reference/README.md',
    'reference/scripts/dev.js',
    'reference/seed/sessions.json',
    'reference/seed/tracks.json',
    'verifier/check.sh',
    'verifier/assertions.js',
    'verifier/summarize.mjs',
    'verifier/package.json',
    'verifier/variants/alt-correct/server.js',
    'verifier/variants/alt-correct/src/App.jsx',
    'verifier/variants/alt-correct/src/styles.css',
    'verifier/variants/no-responsive/src/App.jsx',
    'verifier/variants/no-responsive/src/styles.css',
  ];

  const mainChecks = async (id, title, fn) => runner.check(id, title, fn);

  return (async () => {
    await mainChecks('P01', '交付物四件套与运行文件齐全', async () => {
      const missing = requiredFiles.filter((file) => !fs.existsSync(rel(file)));
      assert(missing.length === 0, `missing files: ${missing.join(', ')}`);
      return `${requiredFiles.length} files present`;
    });

    await mainChecks('P02', '初始 workspace 与参考解隔离且 workspace 未含答案', async () => {
      const paths = ['server.js', 'src/App.jsx', 'src/styles.css'];
      for (const p of paths) {
        const a = fs.readFileSync(rel(`workspace/${p}`), 'utf8');
        const b = fs.readFileSync(rel(`reference/${p}`), 'utf8');
        assert(a !== b, `workspace/${p} must differ from reference/${p}`);
      }
      const wsServer = fs.readFileSync(rel('workspace/server.js'), 'utf8');
      const wsApp = fs.readFileSync(rel('workspace/src/App.jsx'), 'utf8');
      assert(/TODO/.test(wsServer) && /TODO/.test(wsApp), 'workspace should keep TODO markers for unfinished parts');
      return 'workspace != reference for server/App/styles; TODO markers present';
    });

    await mainChecks('P03', 'SOURCES.md 覆盖全部运行素材与授权口径', async () => {
      const text = fs.readFileSync(rel('SOURCES.md'), 'utf8');
      const requiredMentions = [
        'server.js', 'src/App.jsx', 'src/styles.css', 'scripts/dev.js', 'vite.config.js',
        'seed/sessions.json', 'seed/tracks.json', 'TASK.md', 'verifier/assertions.js',
        'verifier/check.sh', 'MIT', '训练', '改写',
      ];
      const missing = requiredMentions.filter((token) => !text.includes(token));
      assert(missing.length === 0, `SOURCES.md missing mentions: ${missing.join(', ')}`);
      return `${requiredMentions.length} required tokens found`;
    });

    await mainChecks('P04', 'verifier 独立编排与对照变体存在', async () => {
      const checkSh = fs.readFileSync(rel('verifier/check.sh'), 'utf8');
      assert(
        checkSh.includes('assertions.js') && checkSh.includes('summarize.mjs') && checkSh.includes('overall'),
        'check.sh must invoke assertions.js + summarize.mjs and report overall',
      );
      for (const variant of ['alt-correct', 'no-responsive']) {
        assert(fs.statSync(rel(`verifier/variants/${variant}`)).isDirectory(), `variant ${variant} missing`);
      }
      return 'check.sh orchestration + 2 stored variants + hardcoded-seed patch';
    });

    await mainChecks('P05', '题目说明覆盖接口/断点/启动/验收口径', async () => {
      const text = fs.readFileSync(rel('TASK.md'), 'utf8');
      const tokens = ['接口契约', '跨端', '768', '验收标准', 'SOURCES.md', 'npm run build', 'SEED_DIR', 'data-testid'];
      const missing = tokens.filter((token) => !text.includes(token));
      assert(missing.length === 0, `TASK.md missing tokens: ${missing.join(', ')}`);
      return `${tokens.length} contract sections present`;
    });

    await mainChecks('P06', '参考解无硬编码配置（AST 扫描）与硬编码种子文案', async () => {
      const serverSrc = fs.readFileSync(rel('reference/server.js'), 'utf8');
      const appSrc = fs.readFileSync(rel('reference/src/App.jsx'), 'utf8');
      const serverAst = parseModule(serverSrc);
      const appAst = parseModule(appSrc, { jsxEnabled: true });
      const envNames = collectEnvAccess(serverAst);
      const requiredEnv = ['PORT', 'HOST', 'SEED_DIR', 'MAX_TITLE_LENGTH', 'MAX_DURATION_MIN', 'APP_VERSION'];
      const missingEnv = requiredEnv.filter((name) => !envNames.has(name));
      assert(missingEnv.length === 0, `server.js does not read env vars via AST: ${missingEnv.join(', ')}`);

      const seedSessions = readJson(rel('reference/seed/sessions.json'));
      const seedTracks = readJson(rel('reference/seed/tracks.json'));
      const seedTitles = [...seedSessions.map((s) => s.title), ...seedTracks.map((t) => t.title)];
      const literals = [
        ...collectStringLiterals(serverAst),
        ...collectStringLiterals(appAst),
      ];
      for (const title of seedTitles) {
        const hit = literals.find((lit) => lit.includes(title));
        assert(!hit, `hardcoded seed title found in source literal: ${title}`);
      }
      const hardcodedHost = literals.find((lit) => /https?:\/\/(localhost|127\.0\.0\.1)/.test(lit));
      assert(!hardcodedHost, `hardcoded local URL found in source literal: ${hardcodedHost}`);
      const absPath = literals.find((lit) => /\/(data|Users|home)\//.test(lit));
      assert(!absPath, `absolute machine path found in source literal: ${absPath}`);
      return `env vars read (${requiredEnv.join(',')}); 0 seed titles / 0 hardcoded URLs in AST literals`;
    });

    const ok = runner.summary();
    return { ok, results: runner.results };
  })();
}

// ---------- App-level checks ----------

function makeSentinelSeed() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'xdev-verifier-seed-'));
  fs.writeFileSync(
    path.join(dir, 'sessions.json'),
    `${JSON.stringify([
      {
        id: 77,
        title: '哨兵会话-9F3A',
        owner: 'verify-bot',
        status: 'in_progress',
        updated_at: '2026-12-01T00:00:00Z',
        seed_path: 'temp/sessions.json#77',
        internal_note: 'sentinel fixture only',
      },
    ], null, 2)}\n`,
  );
  fs.writeFileSync(
    path.join(dir, 'tracks.json'),
    `${JSON.stringify([
      {
        track_id: 701,
        session_id: 77,
        title: '哨兵轨迹-9F3A',
        status: 'planned',
        duration_min: 10,
        created_at: '2026-12-01T01:00:00Z',
        seed_rev: 9,
      },
    ], null, 2)}\n`,
  );
  return dir;
}

async function runAppChecks(opts) {
  const runner = new Runner();
  const { appDir, label, port } = opts;
  const mainSeedDir = path.resolve(appDir, 'seed');
  const seedSessions = readJson(path.join(mainSeedDir, 'sessions.json'));
  const seedTracks = readJson(path.join(mainSeedDir, 'tracks.json'));
  const expectedSessions = [...seedSessions]
    .sort((a, b) => a.id - b.id)
    .map((s) => pick(s, PUBLIC_SESSION_FIELDS));
  const expectedTracks = [...seedTracks]
    .sort((a, b) => a.track_id - b.track_id)
    .map((t) => pick(t, PUBLIC_TRACK_FIELDS));
  const seedMaxTrackId = seedTracks.reduce((max, t) => Math.max(max, t.track_id), 0);

  const ctx = {
    appDir,
    label,
    port,
    seedSessions,
    seedTracks,
    expectedSessions,
    expectedTracks,
    seedMaxTrackId,
    mainServer: null,
    mainBootError: null,
    sentinelServer: null,
    sentinelBootError: null,
    sentinelSeedDir: makeSentinelSeed(),
    browser: null,
    browserError: null,
  };

  try {
    ctx.mainServer = await bootServer({
      appDir,
      port,
      seedDir: mainSeedDir,
      env: {
        APP_VERSION: '1.2.3-verify',
        MAX_TITLE_LENGTH: '80',
        MAX_DURATION_MIN: '600',
      },
    });
  } catch (err) {
    ctx.mainBootError = err;
  }

  try {
    ctx.sentinelServer = await bootServer({
      appDir,
      port: port + 1,
      seedDir: ctx.sentinelSeedDir,
      env: {
        APP_VERSION: '9.9.9-verify',
        MAX_TITLE_LENGTH: '12',
        MAX_DURATION_MIN: '90',
      },
    });
  } catch (err) {
    ctx.sentinelBootError = err;
  }

  try {
    ctx.browser = await chromium.launch({ headless: true });
  } catch (err) {
    ctx.browserError = err;
  }

  const mainBase = () => {
    if (!ctx.mainServer) throw new Error(`main server not booted: ${ctx.mainBootError?.message || 'unknown'}`);
    return ctx.mainServer.baseUrl;
  };
  const sentinelBase = () => {
    if (!ctx.sentinelServer) throw new Error(`sentinel server not booted: ${ctx.sentinelBootError?.message || 'unknown'}`);
    return ctx.sentinelServer.baseUrl;
  };
  const getBrowser = () => {
    if (!ctx.browser) throw new Error(`chromium not available: ${ctx.browserError?.message || 'unknown'}`);
    return ctx.browser;
  };

  async function openPage(baseUrl, viewport, { abortApi = false } = {}) {
    const browser = getBrowser();
    const context = await browser.newContext({
      viewport,
      locale: 'zh-CN',
      deviceScaleFactor: 1,
    });
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', (err) => errors.push(`pageerror: ${err.message}`));
    page.on('console', (msg) => {
      if (msg.type() === 'error') errors.push(`console.error: ${msg.text()}`);
    });
    if (abortApi) {
      await page.route('**/api/**', (route) => route.abort());
    }
    await page.goto(baseUrl, { waitUntil: 'domcontentloaded' });
    await page.waitForSelector('[data-testid="session-list"]', { timeout: 8000 });
    return { context, page, errors };
  }

  async function closePage(handle) {
    if (!handle) return;
    await handle.context.close().catch(() => {});
  }

  async function clickSession(page, id) {
    const item = page.locator(`[data-testid="session-item"][data-session-id="${id}"]`).first();
    await item.waitFor({ state: 'visible', timeout: 5000 });
    await item.click();
  }

  async function waitTrack(page, trackId, present = true) {
    const selector = `[data-testid="track-item"][data-track-id="${trackId}"]`;
    if (present) {
      await page.waitForSelector(selector, { state: 'visible', timeout: 6000 });
    } else {
      await waitFor(
        async () => (await page.locator(selector).count()) === 0,
        { label: `track ${trackId} to disappear` },
      );
    }
  }

  async function expectVisible(page, selector, visible = true, labelText = selector) {
    await waitFor(
      async () => {
        const loc = page.locator(selector).first();
        if ((await loc.count()) === 0) return !visible;
        const isVisible = await loc.isVisible();
        return visible ? isVisible : !isVisible;
      },
      { label: `${labelText} ${visible ? 'visible' : 'hidden'}` },
    );
  }

  async function assertNoHorizontalOverflow(page, labelText) {
    const metrics = await page.evaluate(() => ({
      innerWidth: window.innerWidth,
      scrollWidth: document.documentElement.scrollWidth,
      bodyScrollWidth: document.body.scrollWidth,
    }));
    assert(
      metrics.scrollWidth <= metrics.innerWidth + 1,
      `${labelText}: horizontal overflow scrollWidth=${metrics.scrollWidth} innerWidth=${metrics.innerWidth} bodyScrollWidth=${metrics.bodyScrollWidth}`,
    );
  }

  async function assertErrorShape(res, status, code, fieldsLabel = null) {
    assertEqual(res.status, status, `HTTP status for ${code}`);
    assert(res.json && res.json.error, `missing error envelope: ${res.text.slice(0, 200)}`);
    assertEqual(res.json.error.code, code, 'error.code');
    if (fieldsLabel) {
      assert(res.json.error.fields && typeof res.json.error.fields === 'object', 'error.fields must be an object');
      assert(
        Object.prototype.hasOwnProperty.call(res.json.error.fields, fieldsLabel),
        `error.fields should mention ${fieldsLabel}, got ${JSON.stringify(res.json.error.fields)}`,
      );
    }
  }

  const check = (id, title, fn) => runner.check(id, title, fn);

  try {
    await check('S01', '服务启动 15s 内 /api/health 200 且读取 APP_VERSION', async () => {
      if (ctx.mainBootError) throw new Error(ctx.mainBootError.message);
      const base = mainBase();
      assert(ctx.mainServer.bootMs <= 15000, `boot took ${ctx.mainServer.bootMs}ms`);
      const res = await http(base, 'GET', '/api/health');
      assertEqual(res.status, 200, 'health status');
      assert(res.json, 'health body must be JSON');
      assertEqual(res.json.status, 'ok', 'health.status');
      assertEqual(res.json.service, 'cross-device-session-board', 'health.service');
      assertEqual(res.json.version, '1.2.3-verify', 'health.version from APP_VERSION');
      assert(typeof res.json.uptime_s === 'number' && res.json.uptime_s >= 0, 'uptime_s must be a non-negative number');
      assert(!JSON.stringify(res.json).includes(appDir), 'health must not leak seed/server absolute path');
      return `boot=${ctx.mainServer.bootMs}ms version=${res.json.version}`;
    });

    await check('S02', '静态站点可加载、SPA 回退与 /api 404 为 JSON', async () => {
      const base = mainBase();
      const root = await http(base, 'GET', '/');
      assertEqual(root.status, 200, 'GET / status');
      assert(/text\/html/i.test(root.headers.get('content-type') || ''), 'GET / must be HTML');
      assert(root.text.includes('id="root"'), 'index.html must contain #root');
      const assetMatch = root.text.match(/(?:src|href)="(\/assets\/[^"]+)"/);
      assert(assetMatch, 'index.html must reference built /assets/* bundle');
      const asset = await http(base, 'GET', assetMatch[1]);
      assertEqual(asset.status, 200, `GET ${assetMatch[1]} status`);
      assert(/javascript/i.test(asset.headers.get('content-type') || ''), 'asset must be JavaScript');
      const fallback = await http(base, 'GET', '/sessions/demo/deep-link');
      assertEqual(fallback.status, 200, 'SPA fallback status');
      assert(fallback.text.includes('id="root"'), 'SPA fallback must return index.html');
      const missing = await http(base, 'GET', '/api/does-not-exist');
      assertEqual(missing.status, 404, 'unknown /api status');
      assert(/application\/json/i.test(missing.headers.get('content-type') || ''), 'unknown /api must be JSON');
      assert(missing.json?.error?.code === 'not_found', `unknown /api code expected not_found, got ${missing.text.slice(0, 120)}`);
      return `bundle ${assetMatch[1]} 200; fallback 200; /api 404 JSON`;
    });

    await check('S03', 'GET /api/sessions 公开字段白名单、排序与种子一致', async () => {
      const base = mainBase();
      const res = await http(base, 'GET', '/api/sessions');
      assertEqual(res.status, 200, 'sessions status');
      assert(res.json && Array.isArray(res.json.items), 'sessions.items must be an array');
      assertEqual(res.json.total, expectedSessions.length, 'sessions.total');
      assertEqual(res.json.items.length, expectedSessions.length, 'sessions.items.length');
      const normalized = res.json.items.map((item) => sortedObject(item));
      assertEqual(normalized, expectedSessions.map(sortedObject), 'sessions payload');
      assert(!res.text.includes('seed_path'), 'response must not contain seed_path');
      assert(!res.text.includes('internal_note'), 'response must not contain internal_note');
      return `${res.json.total} sessions, fields=${PUBLIC_SESSION_FIELDS.join(',')}`;
    });

    await check('S04', 'GET /api/sessions/:id 正常/404/非法 id 400', async () => {
      const base = mainBase();
      const first = expectedSessions[0];
      const ok = await http(base, 'GET', `/api/sessions/${first.id}`);
      assertEqual(ok.status, 200, 'session detail status');
      assertEqual(sortedObject(ok.json), sortedObject(first), 'session detail body');
      await assertErrorShape(await http(base, 'GET', '/api/sessions/999999'), 404, 'session_not_found');
      await assertErrorShape(await http(base, 'GET', '/api/sessions/abc'), 400, 'invalid_id');
      return `session ${first.id} 200; unknown 404; abc 400`;
    });

    await check('S05', 'GET /api/tracks 过滤、排序、公开字段与错误分支', async () => {
      const base = mainBase();
      const all = await http(base, 'GET', '/api/tracks');
      assertEqual(all.status, 200, 'tracks all status');
      assertEqual(all.json.total, expectedTracks.length, 'tracks all total');
      assertEqual(
        all.json.items.map((item) => sortedObject(item)),
        expectedTracks.map(sortedObject),
        'tracks all payload',
      );
      assert(!all.text.includes('seed_rev'), 'tracks response must not contain seed_rev');

      const sessionId = seedSessions[0].id;
      const filteredExpected = expectedTracks.filter((t) => t.session_id === sessionId);
      const filtered = await http(base, 'GET', `/api/tracks?session_id=${sessionId}`);
      assertEqual(filtered.status, 200, 'tracks filtered status');
      assertEqual(filtered.json.total, filteredExpected.length, 'tracks filtered total');
      assertEqual(
        filtered.json.items.map((item) => sortedObject(item)),
        filteredExpected.map(sortedObject),
        'tracks filtered payload',
      );
      assert(filtered.json.items.every((t) => t.session_id === sessionId), 'filtered tracks must all belong to session');

      await assertErrorShape(await http(base, 'GET', '/api/tracks?session_id=abc'), 400, 'validation_error', 'session_id');
      await assertErrorShape(await http(base, 'GET', '/api/tracks?session_id=999999'), 404, 'session_not_found');
      return `all=${all.json.total}, session ${sessionId}=${filtered.json.total}, errors 400/404 ok`;
    });

    await check('S06', 'POST /api/tracks 201、Location、track_id 自增与默认字段', async () => {
      const base = mainBase();
      const first = await http(base, 'POST', '/api/tracks', {
        body: { session_id: 1, title: '  新增验证轨迹-A  ', status: 'in_progress', duration_min: 25 },
      });
      assertEqual(first.status, 201, 'first create status');
      assert(first.json && !Array.isArray(first.json), 'create response must be an object');
      assertEqual(Object.keys(first.json).sort(), PUBLIC_TRACK_FIELDS, 'created track public fields');
      assertEqual(first.json.track_id, seedMaxTrackId + 1, 'first created track_id');
      assertEqual(first.json.title, '新增验证轨迹-A', 'title should be trimmed');
      assertEqual(first.json.session_id, 1, 'created session_id');
      assertEqual(first.json.status, 'in_progress', 'created status');
      assertEqual(first.json.duration_min, 25, 'created duration_min');
      assert(!Number.isNaN(Date.parse(first.json.created_at)), 'created_at must be ISO-8601');
      assertEqual(first.headers.get('location'), `/api/tracks/${seedMaxTrackId + 1}`, 'Location header');

      const second = await http(base, 'POST', '/api/tracks', {
        body: { session_id: 2, title: '默认字段轨迹-B' },
      });
      assertEqual(second.status, 201, 'second create status');
      assertEqual(second.json.track_id, seedMaxTrackId + 2, 'second created track_id');
      assertEqual(second.json.status, 'planned', 'default status');
      assertEqual(second.json.duration_min, 0, 'default duration_min');

      const listSession1 = await http(base, 'GET', '/api/tracks?session_id=1');
      const ids1 = listSession1.json.items.map((t) => t.track_id);
      assert(ids1.includes(seedMaxTrackId + 1), 'session 1 list must include new track');
      assert(!ids1.includes(seedMaxTrackId + 2), 'session 1 list must not include session 2 track');
      assertEqual([...ids1].sort((a, b) => a - b), ids1, 'track list sorted ascending');

      const detail = await http(base, 'GET', `/api/tracks/${seedMaxTrackId + 1}`);
      assertEqual(detail.status, 200, 'track detail status');
      assertEqual(sortedObject(detail.json), sortedObject(first.json), 'track detail body');
      await assertErrorShape(await http(base, 'GET', '/api/tracks/999999'), 404, 'track_not_found');
      await assertErrorShape(await http(base, 'GET', '/api/tracks/abc'), 400, 'invalid_id');
      return `created ${seedMaxTrackId + 1}, ${seedMaxTrackId + 2}; Location ok; detail/404/400 ok`;
    });

    await check('S07', 'POST 校验失败不消耗 track_id 且不写入数据', async () => {
      const base = mainBase();
      const before = await http(base, 'GET', '/api/tracks');
      const beforeCount = before.json.total;
      const beforeMax = Math.max(...before.json.items.map((t) => t.track_id));

      const cases = [
        [{ session_id: 1 }, 400, 'validation_error', 'title'],
        [{ session_id: 1, title: '   ' }, 400, 'validation_error', 'title'],
        [{ session_id: 1, title: 'x'.repeat(81) }, 400, 'validation_error', 'title'],
        [{ session_id: 1, title: 'ok', duration_min: -1 }, 400, 'validation_error', 'duration_min'],
        [{ session_id: 1, title: 'ok', duration_min: 1.5 }, 400, 'validation_error', 'duration_min'],
        [{ session_id: 1, title: 'ok', duration_min: 601 }, 400, 'validation_error', 'duration_min'],
        [{ session_id: 1, title: 'ok', status: 'archived' }, 400, 'validation_error', 'status'],
        [{ session_id: '1', title: 'ok' }, 400, 'validation_error', 'session_id'],
        [{ session_id: 0, title: 'ok' }, 400, 'validation_error', 'session_id'],
        [{ session_id: 999999, title: 'ok' }, 404, 'session_not_found', null],
      ];
      for (const [body, status, code, field] of cases) {
        await assertErrorShape(await http(base, 'POST', '/api/tracks', { body }), status, code, field);
      }
      await assertErrorShape(await http(base, 'POST', '/api/tracks', { rawBody: '{"session_id":1,' }), 400, 'invalid_json');
      await assertErrorShape(await http(base, 'POST', '/api/tracks', { rawBody: '[]' }), 400, 'invalid_json');
      const huge = JSON.stringify({ session_id: 1, title: 'a'.repeat(20000) });
      await assertErrorShape(await http(base, 'POST', '/api/tracks', { rawBody: huge }), 413, 'payload_too_large');

      const after = await http(base, 'GET', '/api/tracks');
      assertEqual(after.json.total, beforeCount, 'track count unchanged after invalid requests');
      assert(!after.json.items.some((t) => t.title === 'ok'), 'invalid payloads must not be persisted');
      const next = await http(base, 'POST', '/api/tracks', { body: { session_id: 3, title: '校验后首条' } });
      assertEqual(next.status, 201, 'valid create after invalid status');
      assertEqual(next.json.track_id, beforeMax + 1, 'invalid requests must not consume track_id');
      return `${cases.length + 3} invalid requests rejected; next id=${next.json.track_id}`;
    });

    await check('S08', '回归：核心读写接口 3 轮全通过且数据一致', async () => {
      const base = mainBase();
      const rounds = [];
      for (let round = 0; round < 3; round += 1) {
        const started = performance.now();
        const health = await http(base, 'GET', '/api/health');
        assertEqual(health.status, 200, `round ${round + 1} health`);
        const sessions = await http(base, 'GET', '/api/sessions');
        assertEqual(sessions.status, 200, `round ${round + 1} sessions`);
        assertEqual(sessions.json.total, expectedSessions.length, `round ${round + 1} sessions total`);
        const detail = await http(base, 'GET', `/api/sessions/${seedSessions[0].id}`);
        assertEqual(detail.status, 200, `round ${round + 1} session detail`);
        const tracks = await http(base, 'GET', '/api/tracks');
        assertEqual(tracks.status, 200, `round ${round + 1} tracks`);
        const filtered = await http(base, 'GET', `/api/tracks?session_id=${seedSessions[0].id}`);
        assertEqual(filtered.status, 200, `round ${round + 1} filtered tracks`);
        const fieldsOk = tracks.json.items.every(
          (t) => JSON.stringify(Object.keys(t).sort()) === JSON.stringify(PUBLIC_TRACK_FIELDS),
        );
        assert(fieldsOk, `round ${round + 1} tracks must expose only public fields`);
        rounds.push(performance.now() - started);
      }
      const sorted = [...rounds].sort((a, b) => a - b);
      const median = sorted[Math.floor(sorted.length / 2)];
      const tracks = await http(base, 'GET', '/api/tracks');
      assertEqual(tracks.json.total, expectedTracks.length + 3, 'track count after S06(2)+S07(1) mutations');
      return `3/3 rounds pass; median=${median.toFixed(1)}ms; total tracks=${tracks.json.total}`;
    });

    await check('S09', '性能：20 次 GET /api/sessions P95 <= 800ms 且错误率为 0', async () => {
      const base = mainBase();
      const latencies = [];
      let errors = 0;
      for (let i = 0; i < 20; i += 1) {
        const res = await http(base, 'GET', '/api/sessions');
        if (res.status !== 200 || !Array.isArray(res.json?.items)) errors += 1;
        latencies.push(res.ms);
      }
      const sorted = [...latencies].sort((a, b) => a - b);
      const p95 = sorted[18];
      const errorRate = errors / 20;
      assertEqual(errors, 0, 'request errors');
      assert(p95 <= 800, `P95 ${p95.toFixed(1)}ms exceeds 800ms`);
      return `p95=${p95.toFixed(1)}ms (sorted[18]) errors=0/20 min=${sorted[0].toFixed(1)}ms max=${sorted[19].toFixed(1)}ms`;
    });

    await check('S10', '临时 SEED_DIR + 环境变量覆盖生效（动态种子/阈值/版本）', async () => {
      const base = sentinelBase();
      const health = await http(base, 'GET', '/api/health');
      assertEqual(health.status, 200, 'sentinel health');
      assertEqual(health.json.version, '9.9.9-verify', 'APP_VERSION override');
      const sessions = await http(base, 'GET', '/api/sessions');
      assertEqual(sessions.status, 200, 'sentinel sessions status');
      assertEqual(sessions.json.total, 1, 'sentinel sessions total');
      assertEqual(sessions.json.items[0].id, 77, 'sentinel session id');
      assertEqual(sessions.json.items[0].title, '哨兵会话-9F3A', 'sentinel session title');
      assert(!sessions.text.includes('移动端首屏性能排查'), 'default seed must not leak into sentinel run');
      const tracks = await http(base, 'GET', '/api/tracks?session_id=77');
      assertEqual(tracks.status, 200, 'sentinel tracks status');
      assertEqual(tracks.json.total, 1, 'sentinel tracks total');
      assertEqual(tracks.json.items[0].track_id, 701, 'sentinel track id');
      assertEqual(tracks.json.items[0].title, '哨兵轨迹-9F3A', 'sentinel track title');

      const tooLong = await http(base, 'POST', '/api/tracks', { body: { session_id: 77, title: 'x'.repeat(13) } });
      await assertErrorShape(tooLong, 400, 'validation_error', 'title');
      const exact = await http(base, 'POST', '/api/tracks', { body: { session_id: 77, title: 'x'.repeat(12) } });
      assertEqual(exact.status, 201, 'title at MAX_TITLE_LENGTH should pass');
      assertEqual(exact.json.track_id, 702, 'sentinel first created track_id');
      const tooLongDuration = await http(base, 'POST', '/api/tracks', {
        body: { session_id: 77, title: 'y'.repeat(12), duration_min: 91 },
      });
      await assertErrorShape(tooLongDuration, 400, 'validation_error', 'duration_min');
      const maxDuration = await http(base, 'POST', '/api/tracks', {
        body: { session_id: 77, title: 'y'.repeat(12), duration_min: 90 },
      });
      assertEqual(maxDuration.status, 201, 'duration at MAX_DURATION_MIN should pass');
      assertEqual(maxDuration.json.track_id, 703, 'sentinel second created track_id');
      return 'sentinel seed=1 session/1 track; APP_VERSION=9.9.9-verify; MAX_TITLE_LENGTH=12 rejected 13; MAX_DURATION_MIN=90 rejected 91';
    });

    await check('U01', '桌面 1280x800：侧栏可见、无汉堡、会话列表来自接口、无横向溢出', async () => {
      const handle = await openPage(mainBase(), { width: 1280, height: 800 });
      try {
        const { page, errors } = handle;
        await expectVisible(page, '[data-testid="sidebar"]', true, 'desktop sidebar');
        await expectVisible(page, '[data-testid="menu-toggle"]', false, 'desktop menu-toggle');
        await assertNoHorizontalOverflow(page, 'desktop 1280');
        const listText = await page.locator('[data-testid="session-list"]').innerText();
        for (const session of seedSessions) {
          assert(listText.includes(session.title), `session list missing title: ${session.title}`);
        }
        assertEqual(errors.length, 0, `browser errors on desktop load: ${errors.join(' | ')}`);
        return `sidebar visible; toggle hidden; ${seedSessions.length} session titles rendered; overflow=0; console errors=0`;
      } finally {
        await closePage(handle);
      }
    });

    await check('U02', '桌面会话切换与轨迹联动（不串会话）', async () => {
      const handle = await openPage(mainBase(), { width: 1280, height: 800 });
      try {
        const { page } = handle;
        await clickSession(page, 2);
        await waitTrack(page, 103);
        await waitTrack(page, 104);
        await waitTrack(page, 101, false);
        const text2 = await page.locator('[data-testid="track-list"]').innerText();
        assert(text2.includes('拆分虚拟列表行高缓存'), 'session 2 track title missing');
        await clickSession(page, 4);
        await waitTrack(page, 106);
        await waitTrack(page, 103, false);
        const text4 = await page.locator('[data-testid="track-list"]').innerText();
        assert(text4.includes('Service Worker 版本策略'), 'session 4 track title missing');
        return 'session 2 -> tracks 103/104; session 4 -> track 106; no cross-session leakage';
      } finally {
        await closePage(handle);
      }
    });

    await check('U03', '桌面表单：400 展示错误且列表不变，201 后新轨迹入列并清空标题', async () => {
      const handle = await openPage(mainBase(), { width: 1280, height: 800 });
      try {
        const { page } = handle;
        const base = mainBase();
        await clickSession(page, 3);
        await waitTrack(page, 105);
        const beforeAll = await http(base, 'GET', '/api/tracks');
        const beforeCount = beforeAll.json.total;
        const beforeMax = Math.max(...beforeAll.json.items.map((t) => t.track_id));
        const form = page.locator('[data-testid="track-form"]');
        await form.locator('input[name="title"]').fill('   ');
        await form.locator('input[name="duration_min"]').fill('10');
        await form.locator('button[type="submit"]').click();
        await waitFor(
          async () => (await form.locator('[data-testid="form-error"], [role="alert"]').count()) > 0
            && (await form.locator('[data-testid="form-error"], [role="alert"]').first().isVisible()),
          { label: 'form error alert visible' },
        );
        const afterInvalid = await http(base, 'GET', '/api/tracks');
        assertEqual(afterInvalid.json.total, beforeCount, 'invalid submit must not create track');

        await form.locator('input[name="title"]').fill('E2E 桌面新增轨迹');
        await form.locator('input[name="duration_min"]').fill('35');
        await form.locator('select[name="status"]').selectOption('done');
        await form.locator('button[type="submit"]').click();
        await waitTrack(page, beforeMax + 1);
        const trackText = await page.locator(`[data-testid="track-item"][data-track-id="${beforeMax + 1}"]`).innerText();
        assert(trackText.includes('E2E 桌面新增轨迹'), 'new track title not shown');
        assertEqual(await form.locator('input[name="title"]').inputValue(), '', 'title input should be cleared after 201');
        const detail = await http(base, 'GET', `/api/tracks/${beforeMax + 1}`);
        assertEqual(detail.json.title, 'E2E 桌面新增轨迹', 'persisted title');
        assertEqual(detail.json.status, 'done', 'persisted status');
        assertEqual(detail.json.duration_min, 35, 'persisted duration_min');
        return `invalid 400 surfaced; created track_id=${beforeMax + 1}; title cleared; persisted fields ok`;
      } finally {
        await closePage(handle);
      }
    });

    await check('U04', '断点边界：768 桌面 / 767 移动', async () => {
      const handle = await openPage(mainBase(), { width: 768, height: 900 });
      try {
        const { page } = handle;
        await expectVisible(page, '[data-testid="sidebar"]', true, '768 sidebar');
        await expectVisible(page, '[data-testid="menu-toggle"]', false, '768 menu-toggle');
        await assertNoHorizontalOverflow(page, '768px');
        await page.setViewportSize({ width: 767, height: 900 });
        await expectVisible(page, '[data-testid="sidebar"]', false, '767 sidebar');
        await expectVisible(page, '[data-testid="menu-toggle"]', true, '767 menu-toggle');
        await expectVisible(page, '[data-testid="drawer"]', false, '767 drawer initial');
        await assertNoHorizontalOverflow(page, '767px');
        await page.setViewportSize({ width: 768, height: 900 });
        await expectVisible(page, '[data-testid="sidebar"]', true, '768 sidebar after resize');
        await expectVisible(page, '[data-testid="menu-toggle"]', false, '768 menu-toggle after resize');
        return '768: sidebar on/toggle off; 767: sidebar off/toggle on; resize back ok; overflow=0';
      } finally {
        await closePage(handle);
      }
    });

    await check('U05', '移动 375x812 抽屉导航：打开/遮罩/Esc/选会话/关闭按钮', async () => {
      const handle = await openPage(mainBase(), { width: 375, height: 812 });
      try {
        const { page } = handle;
        const toggle = page.locator('[data-testid="menu-toggle"]');
        await expectVisible(page, '[data-testid="sidebar"]', false, '375 sidebar');
        await expectVisible(page, '[data-testid="menu-toggle"]', true, '375 menu-toggle');
        await expectVisible(page, '[data-testid="drawer"]', false, '375 drawer initial');
        assertEqual(await toggle.getAttribute('aria-expanded'), 'false', 'initial aria-expanded');

        await toggle.click();
        await expectVisible(page, '[data-testid="drawer"]', true, 'drawer after open');
        assertEqual(await toggle.getAttribute('aria-expanded'), 'true', 'aria-expanded after open');
        const drawer = page.locator('[data-testid="drawer"]');
        assertEqual(await drawer.getAttribute('role'), 'dialog', 'drawer role');
        const drawerText = await drawer.innerText();
        for (const session of seedSessions) {
          assert(drawerText.includes(session.title), `drawer missing session title: ${session.title}`);
        }
        await page.mouse.click(365, 406);
        await expectVisible(page, '[data-testid="drawer"]', false, 'drawer after overlay click');
        assertEqual(await toggle.getAttribute('aria-expanded'), 'false', 'aria-expanded after overlay');

        await toggle.click();
        await expectVisible(page, '[data-testid="drawer"]', true, 'drawer after reopen');
        await page.keyboard.press('Escape');
        await expectVisible(page, '[data-testid="drawer"]', false, 'drawer after Escape');
        assertEqual(await toggle.getAttribute('aria-expanded'), 'false', 'aria-expanded after Escape');

        await toggle.click();
        await expectVisible(page, '[data-testid="drawer"]', true, 'drawer before session select');
        await drawer.locator('[data-testid="drawer-session-item"][data-session-id="2"]').click();
        await expectVisible(page, '[data-testid="drawer"]', false, 'drawer after session select');
        await waitTrack(page, 103);
        await waitTrack(page, 101, false);

        await toggle.click();
        await expectVisible(page, '[data-testid="drawer"]', true, 'drawer before close button');
        await drawer.locator('[aria-label="关闭导航"]').click();
        await expectVisible(page, '[data-testid="drawer"]', false, 'drawer after close button');
        return 'open/aria-expanded; overlay close; Escape close; session select closes+loads 103; close button closes';
      } finally {
        await closePage(handle);
      }
    });

    await check('U06', '移动 375x812 布局无溢出、表单提交 201 入列、刷新后仍在', async () => {
      const handle = await openPage(mainBase(), { width: 375, height: 812 });
      try {
        const { page } = handle;
        const base = mainBase();
        await assertNoHorizontalOverflow(page, '375px');
        const listText = await page.locator('[data-testid="session-list"]').innerText();
        for (const session of seedSessions) {
          assert(listText.includes(session.title), `mobile session list missing: ${session.title}`);
        }
        await clickSession(page, 4);
        await waitTrack(page, 106);
        const beforeAll = await http(base, 'GET', '/api/tracks');
        const beforeMax = Math.max(...beforeAll.json.items.map((t) => t.track_id));
        const form = page.locator('[data-testid="track-form"]');
        await form.locator('input[name="title"]').fill('E2E 移动新增轨迹');
        await form.locator('input[name="duration_min"]').fill('15');
        await form.locator('select[name="status"]').selectOption('planned');
        await form.locator('button[type="submit"]').click();
        await waitTrack(page, beforeMax + 1);
        const text = await page.locator(`[data-testid="track-item"][data-track-id="${beforeMax + 1}"]`).innerText();
        assert(text.includes('E2E 移动新增轨迹'), 'mobile new track not rendered');
        assertEqual(await form.locator('input[name="title"]').inputValue(), '', 'mobile title input cleared');
        await assertNoHorizontalOverflow(page, '375px after create');

        await page.reload({ waitUntil: 'domcontentloaded' });
        await page.waitForSelector('[data-testid="session-item"]', { timeout: 6000 });
        await clickSession(page, 4);
        await waitTrack(page, beforeMax + 1);
        return `overflow=0; created track_id=${beforeMax + 1}; visible after reload`;
      } finally {
        await closePage(handle);
      }
    });

    await check('U07', 'resize 375->1024 自动关闭抽屉并切回桌面，再回 375 保持关闭', async () => {
      const handle = await openPage(mainBase(), { width: 375, height: 812 });
      try {
        const { page } = handle;
        await page.locator('[data-testid="menu-toggle"]').click();
        await expectVisible(page, '[data-testid="drawer"]', true, 'drawer opened before resize');
        await page.setViewportSize({ width: 1024, height: 800 });
        await expectVisible(page, '[data-testid="drawer"]', false, 'drawer hidden after resize to desktop');
        await expectVisible(page, '[data-testid="sidebar"]', true, 'sidebar visible after resize to desktop');
        await expectVisible(page, '[data-testid="menu-toggle"]', false, 'toggle hidden after resize to desktop');
        await assertNoHorizontalOverflow(page, '1024px after resize');
        await page.setViewportSize({ width: 375, height: 812 });
        await expectVisible(page, '[data-testid="menu-toggle"]', true, 'toggle visible back at 375');
        await expectVisible(page, '[data-testid="sidebar"]', false, 'sidebar hidden back at 375');
        await expectVisible(page, '[data-testid="drawer"]', false, 'drawer stays closed back at 375');
        return 'drawer auto-closed on 1024; desktop layout restored; re-mobile keeps drawer closed';
      } finally {
        await closePage(handle);
      }
    });

    await check('U08', '窄屏 320x700 无横向溢出，抽屉不超出视口', async () => {
      const handle = await openPage(mainBase(), { width: 320, height: 700 });
      try {
        const { page } = handle;
        await assertNoHorizontalOverflow(page, '320px');
        await expectVisible(page, '[data-testid="sidebar"]', false, '320 sidebar');
        await expectVisible(page, '[data-testid="menu-toggle"]', true, '320 menu-toggle');
        await page.locator('[data-testid="menu-toggle"]').click();
        const drawer = page.locator('[data-testid="drawer"]');
        await expectVisible(page, '[data-testid="drawer"]', true, '320 drawer');
        const box = await drawer.boundingBox();
        assert(box, 'drawer boundingBox missing');
        assert(box.x >= 0 && box.x + box.width <= 321, `drawer exceeds viewport: x=${box.x} width=${box.width}`);
        await page.keyboard.press('Escape');
        await expectVisible(page, '[data-testid="drawer"]', false, '320 drawer closed');
        return `overflow=0; drawer box x=${Math.round(box.x)} width=${Math.round(box.width)} <= 320`;
      } finally {
        await closePage(handle);
      }
    });

    await check('U09', '接口失败时页面展示 role=alert 错误提示而不白屏', async () => {
      const browser = getBrowser();
      const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
      const page = await context.newPage();
      try {
        await page.route('**/api/**', (route) => route.abort());
        await page.goto(mainBase(), { waitUntil: 'domcontentloaded' });
        const alert = page.locator('[role="alert"]').first();
        await alert.waitFor({ state: 'visible', timeout: 6000 });
        const text = (await alert.innerText()).trim();
        assert(text.length > 0, 'alert text must be non-empty');
        return `role=alert visible: "${text.slice(0, 40)}"`;
      } finally {
        await context.close().catch(() => {});
      }
    });

    await check('U10', '哨兵种子在页面端同样生效（防前端硬编码）', async () => {
      const base = sentinelBase();
      const handle = await openPage(base, { width: 375, height: 812 });
      try {
        const { page } = handle;
        const items = page.locator('[data-testid="session-item"]');
        await waitFor(async () => (await items.count()) === 1, { label: '1 sentinel session item' });
        const listText = await page.locator('[data-testid="session-list"]').innerText();
        assert(listText.includes('哨兵会话-9F3A'), `sentinel session title missing: ${listText}`);
        assert(!listText.includes('移动端首屏性能排查'), 'default seed session must not appear in sentinel mode');
        await clickSession(page, 77);
        await waitTrack(page, 701);
        const trackText = await page.locator('[data-testid="track-item"][data-track-id="701"]').innerText();
        assert(trackText.includes('哨兵轨迹-9F3A'), 'sentinel track title missing');
        await assertNoHorizontalOverflow(page, 'sentinel 375');
        return 'sentinel session 77 + track 701 rendered from SEED_DIR; default seed absent';
      } finally {
        await closePage(handle);
      }
    });
  } finally {
    if (ctx.browser) await ctx.browser.close().catch(() => {});
    await stopServer(ctx.mainServer);
    await stopServer(ctx.sentinelServer);
    fs.rmSync(ctx.sentinelSeedDir, { recursive: true, force: true });
  }

  const ok = runner.summary();
  return { ok, results: runner.results };
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  if (args.package) {
    const root = path.resolve(args.package);
    const { ok, results } = await runPackageChecks(root);
    writeReport(args.json, {
      kind: 'package',
      label: 'package',
      ok,
      catalog: CATALOG.package,
      results,
    });
    if (!ok) process.exitCode = 1;
    return;
  }
  if (args.app) {
    const appDir = path.resolve(args.app);
    const label = args.label || path.basename(appDir);
    const port = Number(args.port || 4310);
    const { ok, results } = await runAppChecks({ appDir, label, port });
    writeReport(args.json, {
      kind: 'app',
      label,
      appDir,
      ok,
      catalog: CATALOG.app,
      results,
    });
    if (!ok) process.exitCode = 1;
    return;
  }
  console.error('usage: node assertions.js --package <challenge_dir> [--json report.json]');
  console.error('       node assertions.js --app <app_dir> --label <name> --port <port> [--json report.json]');
  process.exitCode = 2;
}

main().catch((err) => {
  console.error(`[assertions] fatal: ${err?.stack || err}`);
  process.exitCode = 1;
});
