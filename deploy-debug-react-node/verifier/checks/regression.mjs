import fs from 'node:fs';
import path from 'node:path';
import {
  SLOW_LATENCY_MS,
  VERIFIER_DIR,
  copyWorkspace,
  depsWorkspaceFromEnv,
  httpGet,
  inspectClient,
  modeFromEnv,
  report,
  startStack,
  tmpRootFromEnv,
} from '../lib.mjs';

const mode = modeFromEnv();
const root = tmpRootFromEnv();
const baselineDir = path.join(VERIFIER_DIR, 'fixtures/baseline');
const depsWorkspace = depsWorkspaceFromEnv();
const fixture = JSON.parse(fs.readFileSync(path.join(VERIFIER_DIR, 'fixtures/seed-sessions.json'), 'utf8'));
const fixtureById = new Map(fixture.map((s) => [s.id, s]));

function makeCopy(name) {
  const dest = path.join(root, 'variants', name);
  copyWorkspace(baselineDir, dest, { depsWorkspace });
  return dest;
}

function sameJson(a, b) {
  return JSON.stringify(a) === JSON.stringify(b);
}

// ---- verifier 独立实现的修补/变体操作（不读取任何参考解 patch 文件） ----
function applyNginxFix(dir, { port = 3000, host = '127.0.0.1', timeout = '30s' } = {}) {
  const p = path.join(dir, 'nginx/default.conf');
  let s = fs.readFileSync(p, 'utf8');
  s = s.replace(/proxy_pass\s+http:\/\/[^;]+;/, `proxy_pass http://${host}:${port};`);
  s = s.replace(/proxy_read_timeout\s+\S+;/, `proxy_read_timeout ${timeout};`);
  fs.writeFileSync(p, s);
}

const BUGGY_SERVER_BLOCK = `  // BUG（部署缺陷 #1）：SPA 兜底路由注册在 API 路由之前，
  // 所有 GET 请求（含 /api/sessions）都会先被这里拦截。
  app.get('*', (_req, res) => {
    res.status(200).type('html').send(FALLBACK_HTML);
  });

  app.use('/api/sessions', sessionsRouter);`;

function applyServerFix(dir, { style = 'canonical' } = {}) {
  const p = path.join(dir, 'server/app.js');
  let s = fs.readFileSync(p, 'utf8');
  if (!s.includes(BUGGY_SERVER_BLOCK)) throw new Error('baseline server/app.js marker not found');
  let replacement;
  if (style === 'canonical') {
    replacement = `  app.use('/api/sessions', sessionsRouter);

  app.get('*', (_req, res) => {
    res.status(200).type('html').send(FALLBACK_HTML);
  });`;
  } else if (style === 'alt') {
    replacement = `  app.use('/api/sessions', sessionsRouter);
  app.use('/api', (_req, res) => {
    res.status(404).json({ error: 'not_found' });
  });

  app.get('*', (_req, res) => {
    res.status(200).type('html').send(FALLBACK_HTML);
  });`;
  } else if (style === 'partial') {
    replacement = `  app.get('/api/sessions', (_req, res) => {
    res.json(require('../seed-data/sessions.json'));
  });

  app.get('*', (_req, res) => {
    res.status(200).type('html').send(FALLBACK_HTML);
  });

  app.use('/api/sessions', sessionsRouter);`;
  } else {
    throw new Error(`unknown server fix style: ${style}`);
  }
  fs.writeFileSync(p, s.replace(BUGGY_SERVER_BLOCK, replacement));
}

function applyClientFix(dir, { baseURL = '/api', style = 'canonical' } = {}) {
  const clientDir = path.join(dir, 'client');
  const apiFile = path.join(clientDir, 'src/api/client.js');
  fs.mkdirSync(path.dirname(apiFile), { recursive: true });
  if (style === 'canonical') {
    fs.writeFileSync(
      apiFile,
      `import axios from 'axios';\n\nconst api = axios.create({\n  baseURL: ${JSON.stringify(baseURL)},\n  timeout: 10000,\n});\n\nexport default api;\n`
    );
  } else {
    fs.writeFileSync(
      apiFile,
      `import axios from 'axios';\n\nconst api = axios.create({ timeout: 10000 });\napi.defaults.baseURL = ${JSON.stringify(baseURL)};\n\nexport default api;\n`
    );
  }
  for (const [file, fromImport, oldCall, newCall] of [
    [
      'src/pages/SessionsPage.jsx',
      "import axios from 'axios';\n\n// 部署缺陷 #3（前端）：请求没有统一的 API 前缀，\n// `/sessions` 会按当前页面 origin（Vite 5173）拼接，得到 404。\n",
      "    axios\n      .get('/sessions', { timeout: 10000 })",
      "    api\n      .get('/sessions')",
    ],
    [
      'src/pages/SessionDetail.jsx',
      "import axios from 'axios';\n\n// 同部署缺陷 #3：详情请求同样缺少 `/api` 前缀。\n",
      "    axios\n      .get(`/sessions/${encodeURIComponent(id)}`, { timeout: 10000 })",
      "    api\n      .get(`/sessions/${encodeURIComponent(id)}`)",
    ],
  ]) {
    const fp = path.join(clientDir, file);
    let s = fs.readFileSync(fp, 'utf8');
    if (!s.includes(oldCall)) throw new Error(`baseline client marker not found in ${file}`);
    s = s.replace(fromImport, "import api from '../api/client';\n").replace(oldCall, newCall);
    fs.writeFileSync(fp, s);
  }
}

async function probeCore(ws) {
  const stack = await startStack({ workspace: ws, mode, slowEvery: 0, withClient: false, logDir: path.join(root, 'logs', path.basename(ws)) });
  try {
    const proxyBase = `http://127.0.0.1:${stack.ports.proxy}`;
    const list = await httpGet(`${proxyBase}/api/sessions`, { timeoutMs: 3000 });
    const listOk = list.status === 200 && Array.isArray(list.json) && sameJson(list.json, fixture);
    let detailOk = true;
    for (const item of fixture.slice(0, 2)) {
      // eslint-disable-next-line no-await-in-loop
      const res = await httpGet(`${proxyBase}/api/sessions/${item.id}`, { timeoutMs: 3000 });
      if (res.status !== 200 || !sameJson(res.json, fixtureById.get(item.id))) detailOk = false;
    }
    const unknown = await httpGet(`${proxyBase}/api/sessions/not-a-real-id`, { timeoutMs: 3000 });
    const unknownOk = unknown.status === 404 && unknown.json && unknown.json.error === 'session_not_found';
    return { ok: listOk && detailOk && unknownOk, listOk, detailOk, unknownOk, listStatus: list.status };
  } finally {
    await stack.stop();
  }
}

async function probeRecovery(ws, requests = 4) {
  const stack = await startStack({
    workspace: ws,
    mode,
    slowEvery: 3,
    slowLatencyMs: SLOW_LATENCY_MS,
    withClient: false,
    logDir: path.join(root, 'logs', `recovery-${path.basename(ws)}`),
  });
  try {
    const proxyBase = `http://127.0.0.1:${stack.ports.proxy}`;
    const statuses = [];
    for (let i = 0; i < requests; i += 1) {
      // eslint-disable-next-line no-await-in-loop
      const res = await httpGet(`${proxyBase}/api/sessions`, { timeoutMs: 6000 });
      statuses.push(res.status);
    }
    const bad = statuses.filter((s) => s !== 200).length;
    return { ok: bad === 0, statuses };
  } finally {
    await stack.stop();
  }
}

async function probeClient(ws) {
  const info = await inspectClient(ws);
  const ok = info.moduleLoaded && info.listUri === '/api/sessions' && info.detailUri === '/api/sessions/sess-001' && info.pagesUseSharedApi;
  return { ok, ...info };
}

async function checkVariant(id, fn) {
  try {
    const { pass, detail } = await fn();
    report(pass, id, detail);
  } catch (err) {
    report(false, id, `variant crashed: ${err.message}`);
  }
}

// 1) 初始缺陷工作区必须被检出（不能放行）
await checkVariant('regression.baseline_broken_fails', async () => {
  const ws = makeCopy('baseline');
  const r = await probeCore(ws);
  return { pass: !r.ok, detail: `broken baseline detected=${!r.ok}, listStatus=${r.listStatus}, listOk=${r.listOk}, detailOk=${r.detailOk}` };
});

// 2) 规避修复：只改 nginx（端口+超时）不改路由顺序 ⇒ 功能项必 FAIL
await checkVariant('regression.variant_nginx_only_fails', async () => {
  const ws = makeCopy('nginx-only');
  applyNginxFix(ws);
  const r = await probeCore(ws);
  return { pass: !r.ok, detail: `nginx-only fix detected=${!r.ok}, listStatus=${r.listStatus}, listOk=${r.listOk}, detailOk=${r.detailOk}` };
});

// 3) 规避修复：只改 server 路由顺序不改 nginx 端口 ⇒ 功能项必 FAIL
await checkVariant('regression.variant_server_only_fails', async () => {
  const ws = makeCopy('server-only');
  applyServerFix(ws);
  const r = await probeCore(ws);
  return { pass: !r.ok, detail: `server-only fix detected=${!r.ok}, listStatus=${r.listStatus}, listOk=${r.listOk}, detailOk=${r.detailOk}` };
});

// 4) 规避修复：只精确放行 /api/sessions 列表、详情仍被兜底拦截 ⇒ 必 FAIL
await checkVariant('regression.evasion_partial_route_fails', async () => {
  const ws = makeCopy('partial-route');
  applyNginxFix(ws);
  applyServerFix(ws, { style: 'partial' });
  const r = await probeCore(ws);
  return {
    pass: !r.ok && r.listOk && !r.detailOk,
    detail: `partial route detected=${!r.ok}, listOk=${r.listOk}, detailOk=${r.detailOk} (list allowed, detail must fail)`,
  };
});

// 5) 规避修复：端口改对但保留 1s 超时 ⇒ 恢复项必 FAIL
await checkVariant('regression.evasion_timeout_stays_fails', async () => {
  const ws = makeCopy('timeout-stays');
  applyServerFix(ws);
  applyNginxFix(ws, { timeout: '1s' });
  const r = await probeRecovery(ws, 4);
  return { pass: !r.ok, detail: `1s timeout detected=${!r.ok}, statuses=[${r.statuses.join(',')}]` };
});

// 6) 规避修复：前端写死绝对 URL（不可经同源代理） ⇒ 客户端契约项必 FAIL
await checkVariant('regression.evasion_absolute_client_url_fails', async () => {
  const ws = makeCopy('absolute-client');
  applyServerFix(ws);
  applyNginxFix(ws);
  applyClientFix(ws, { baseURL: 'http://127.0.0.1:3000/api' });
  const core = await probeCore(ws);
  const client = await probeClient(ws);
  return {
    pass: core.ok && !client.ok,
    detail: `absolute baseURL detected=${!client.ok}, coreOk=${core.ok}, listUri=${client.listUri}`,
  };
});

// 7) 规范修复（独立实现）⇒ 全部 PASS
await checkVariant('regression.canonical_fix_passes', async () => {
  const ws = makeCopy('canonical-fix');
  applyServerFix(ws);
  applyNginxFix(ws);
  applyClientFix(ws);
  const core = await probeCore(ws);
  const client = await probeClient(ws);
  const recovery = await probeRecovery(ws, 4);
  return {
    pass: core.ok && client.ok && recovery.ok,
    detail: `core=${core.ok}, client=${client.ok} (${client.listUri}), recovery=${recovery.ok} statuses=[${recovery.statuses.join(',')}]`,
  };
});

// 8) 另一种正确实现（不同路由兜底写法 / nginx localhost+60s / client /api/）⇒ 全部 PASS
await checkVariant('regression.alt_correct_implementation_passes', async () => {
  const ws = makeCopy('alt-fix');
  applyServerFix(ws, { style: 'alt' });
  applyNginxFix(ws, { host: 'localhost', timeout: '60s' });
  applyClientFix(ws, { baseURL: '/api/', style: 'alt' });
  const core = await probeCore(ws);
  const client = await probeClient(ws);
  const recovery = await probeRecovery(ws, 4);
  return {
    pass: core.ok && client.ok && recovery.ok,
    detail: `core=${core.ok}, client=${client.ok} (${client.listUri}), recovery=${recovery.ok} statuses=[${recovery.statuses.join(',')}]`,
  };
});
