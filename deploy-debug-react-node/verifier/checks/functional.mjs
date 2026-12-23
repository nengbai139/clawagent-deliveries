import fs from 'node:fs';
import path from 'node:path';
import {
  VERIFIER_DIR,
  httpGet,
  inspectClient,
  modeFromEnv,
  report,
  runViteBuild,
  startStack,
  tmpRootFromEnv,
  workspaceFromEnv,
} from '../lib.mjs';

const workspace = workspaceFromEnv();
const mode = modeFromEnv();
const root = tmpRootFromEnv();
const expected = JSON.parse(fs.readFileSync(path.join(VERIFIER_DIR, 'fixtures/seed-sessions.json'), 'utf8'));
const expectedIds = expected.map((s) => s.id);

function sameJson(a, b) {
  return JSON.stringify(a) === JSON.stringify(b);
}

function hasSchema(item) {
  return (
    item &&
    typeof item.id === 'string' &&
    typeof item.customer === 'string' &&
    typeof item.status === 'string' &&
    typeof item.createdAt === 'string' &&
    !Number.isNaN(Date.parse(item.createdAt))
  );
}

const stack = await startStack({
  workspace,
  mode,
  slowEvery: 0,
  withClient: false,
  logDir: path.join(root, 'functional-stack'),
});

try {
  const proxyBase = `http://127.0.0.1:${stack.ports.proxy}`;
  const list = await httpGet(`${proxyBase}/api/sessions`, { timeoutMs: 3000 });
  report(list.status === 200, 'functional.sessions_status_200', `GET /api/sessions via proxy status=${list.status}`);

  const isArray = Array.isArray(list.json);
  report(
    isArray && list.json.length === expected.length,
    'functional.sessions_json_array',
    `content-type=${list.headers['content-type'] || 'n/a'}, isArray=${isArray}, count=${isArray ? list.json.length : 'n/a'}`
  );

  const schemaOk = isArray && list.json.every(hasSchema) && new Set(list.json.map((s) => s.id)).size === expected.length;
  report(
    schemaOk,
    'functional.sessions_schema_fields',
    `every item has id/customer/status/createdAt(string/ISO) and unique ids=${schemaOk}`
  );

  report(
    isArray && sameJson(list.json, expected),
    'functional.sessions_match_seed_fixture',
    `response deep-equals verifier fixture (${expected.length} records)=${isArray && sameJson(list.json, expected)}`
  );

  let detailAllOk = true;
  const detailFailures = [];
  for (const item of expected) {
    // eslint-disable-next-line no-await-in-loop
    const res = await httpGet(`${proxyBase}/api/sessions/${item.id}`, { timeoutMs: 3000 });
    if (res.status !== 200 || !sameJson(res.json, item)) {
      detailAllOk = false;
      detailFailures.push(`${item.id}:status=${res.status}`);
    }
  }
  report(
    detailAllOk,
    'functional.detail_all_sessions',
    detailAllOk ? `all ${expected.length} ids returned 200 and matched fixture` : `failures: ${detailFailures.join(', ')}`
  );

  const unknown = await httpGet(`${proxyBase}/api/sessions/not-a-real-id`, { timeoutMs: 3000 });
  const unknownOk = unknown.status === 404 && unknown.json && unknown.json.error === 'session_not_found';
  report(unknownOk, 'functional.unknown_detail_404', `status=${unknown.status}, body=${unknown.text.slice(0, 80)}`);

  const client = await inspectClient(workspace);
  report(
    client.moduleLoaded && client.listUri === '/api/sessions',
    'functional.client_base_url_contract',
    `src/api/client.js list URI=${client.listUri}, expected=/api/sessions${client.error ? `, error=${client.error}` : ''}`
  );
  report(
    client.moduleLoaded && client.detailUri === `/api/sessions/${expectedIds[0]}`,
    'functional.client_detail_url_contract',
    `detail URI=${client.detailUri}, expected=/api/sessions/${expectedIds[0]}`
  );
  report(
    client.pagesUseSharedApi,
    'functional.client_pages_use_shared_api',
    `pages import ../api/client and no bare axios=${client.pagesUseSharedApi}`
  );

  const buildOut = path.join(root, 'client-dist');
  const build = await runViteBuild(workspace, buildOut);
  const built = build.code === 0 && fs.existsSync(path.join(buildOut, 'index.html'));
  report(built, 'functional.client_build', `vite build exit=${build.code}, index.html=${fs.existsSync(path.join(buildOut, 'index.html'))}`);
} finally {
  await stack.stop();
}
