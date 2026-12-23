import fs from 'node:fs';
import path from 'node:path';
import {
  EXPECTED_PORTS,
  SLOW_LATENCY_MS,
  VERIFIER_DIR,
  httpGet,
  modeFromEnv,
  parseNginxConfig,
  report,
  startStack,
  tmpRootFromEnv,
  workspaceFromEnv,
} from '../lib.mjs';

const workspace = workspaceFromEnv();
const mode = modeFromEnv();
const root = tmpRootFromEnv();
const fixture = JSON.parse(fs.readFileSync(path.join(VERIFIER_DIR, 'fixtures/seed-sessions.json'), 'utf8'));

const cfg = parseNginxConfig(path.join(workspace, 'nginx/default.conf'));
report(
  cfg.port === EXPECTED_PORTS.api,
  'recovery.nginx_port_matches_server',
  `proxy_pass=${cfg.proxyPass}, parsed port=${cfg.port}, server expected port=${EXPECTED_PORTS.api}`
);
report(
  cfg.timeoutMs !== null && cfg.timeoutMs >= 5000,
  'recovery.nginx_timeout_covers_slow_query',
  `proxy_read_timeout=${cfg.timeoutRaw || 'missing'} (${cfg.timeoutMs ?? 'n/a'}ms), slow latency=${SLOW_LATENCY_MS}ms`
);

const stack = await startStack({
  workspace,
  mode,
  slowEvery: 3,
  slowLatencyMs: SLOW_LATENCY_MS,
  withClient: false,
  logDir: path.join(root, 'recovery-stack'),
});

try {
  const proxyBase = `http://127.0.0.1:${stack.ports.proxy}`;
  const statuses = [];
  const latencies = [];
  let payloadOk = true;
  let slowPayloadOk = false;
  for (let i = 1; i <= 10; i += 1) {
    const started = Date.now();
    // eslint-disable-next-line no-await-in-loop
    const res = await httpGet(`${proxyBase}/api/sessions`, { timeoutMs: 8000 });
    const elapsed = Date.now() - started;
    statuses.push(res.status);
    latencies.push(elapsed);
    const good = res.status === 200 && Array.isArray(res.json) && res.json.length === fixture.length;
    if (!good) payloadOk = false;
    if (i % 3 === 0) slowPayloadOk = good;
  }
  const gatewayErrors = statuses.filter((s) => s !== 200).length;
  report(
    gatewayErrors === 0,
    'recovery.ten_requests_zero_gateway_errors',
    `10 requests statuses=[${statuses.join(',')}], non-200=${gatewayErrors}`
  );

  const sorted = [...latencies].sort((a, b) => a - b);
  const p95Index = Math.min(sorted.length - 1, Math.ceil(sorted.length * 0.95) - 1);
  const p95 = sorted[p95Index];
  report(
    p95 <= 2500,
    'recovery.p95_latency_within_budget',
    `P95=${p95}ms (samples=[${latencies.join(',')}]) threshold=2500ms`
  );

  report(
    slowPayloadOk && payloadOk,
    'recovery.slow_request_payload_correct',
    `request #3/#6/#9 slow path returned valid 6-record JSON=${slowPayloadOk}, all payloads valid=${payloadOk}`
  );

  const list = await httpGet(`${proxyBase}/api/sessions`, { timeoutMs: 4000 });
  const detail = await httpGet(`${proxyBase}/api/sessions/${fixture[0].id}`, { timeoutMs: 4000 });
  const rerunOk =
    list.status === 200 &&
    Array.isArray(list.json) &&
    list.json.length === fixture.length &&
    detail.status === 200 &&
    detail.json &&
    detail.json.id === fixture[0].id;
  report(
    rerunOk,
    'recovery.original_cases_rerun',
    `list status=${list.status}, detail status=${detail.status}, detail.id=${detail.json?.id ?? 'n/a'}`
  );
} finally {
  await stack.stop();
}
