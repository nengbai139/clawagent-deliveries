#!/usr/bin/env node
/**
 * Verifier 执行器：启动被测 server（独立临时 SQLite 文件 + 随机端口 + 随机 token），
 * 按 cases.json 执行 15 个固定场景与性能/前端交互检查，输出 report.md。
 *
 * 用法（一般由 verify.sh 调用）：
 *   node verifier/run_cases.mjs --server-dir solution/server --server-entry index.js \
 *     --client-dir solution/client --deps-client workspace/client --target-label solution \
 *     --report verifier/report.md
 */

import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import fs from 'node:fs';
import net from 'node:net';
import os from 'node:os';
import path from 'node:path';
import { spawn, spawnSync } from 'node:child_process';
import { performance } from 'node:perf_hooks';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '..');

function parseArgs(argv) {
  const args = {};
  for (let i = 0; i < argv.length; i += 1) {
    const key = argv[i];
    if (!key.startsWith('--')) throw new Error(`unexpected argument: ${key}`);
    const value = argv[i + 1];
    if (value === undefined) throw new Error(`missing value for ${key}`);
    args[key.slice(2)] = value;
    i += 1;
  }
  return args;
}

const args = parseArgs(process.argv.slice(2));
const serverDir = path.resolve(args['server-dir'] || path.join(ROOT, 'solution', 'server'));
const serverEntry = args['server-entry'] || 'index.js';
const clientDir = path.resolve(args['client-dir'] || path.join(ROOT, 'solution', 'client'));
const depsClientDir = path.resolve(args['deps-client'] || path.join(ROOT, 'workspace', 'client'));
const targetLabel = args['target-label'] || 'solution';
const reportPath = path.resolve(args.report || path.join(HERE, 'report.md'));
const summaryJsonPath = args['summary-json'] ? path.resolve(args['summary-json']) : null;

const runId = `r${Date.now().toString(36)}${crypto.randomBytes(3).toString('hex')}`;
const token = `verify-${crypto.randomBytes(8).toString('hex')}`;
const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'trajectory-verifier-'));

function substitute(value, replacements) {
  if (typeof value === 'string') {
    let out = value;
    for (const [key, replacement] of Object.entries(replacements)) {
      out = out.split(key).join(replacement);
    }
    return out;
  }
  if (Array.isArray(value)) return value.map((item) => substitute(item, replacements));
  if (value && typeof value === 'object') {
    return Object.fromEntries(
      Object.entries(value).map(([key, item]) => [key, substitute(item, replacements)]),
    );
  }
  return value;
}

function getFreePort() {
  return new Promise((resolve, reject) => {
    const server = net.createServer();
    server.unref();
    server.on('error', reject);
    server.listen(0, '127.0.0.1', () => {
      const { port } = server.address();
      server.close(() => resolve(port));
    });
  });
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function truncate(text, max = 400) {
  const value = String(text ?? '').replace(/\s+/g, ' ').trim();
  return value.length > max ? `${value.slice(0, max)}…` : value;
}

async function request(baseUrl, authToken, spec) {
  const headers = {};
  if (spec.auth !== false) headers.Authorization = `Bearer ${authToken}`;
  let body;
  if (spec.body !== undefined) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(spec.body);
  }
  const response = await fetch(`${baseUrl}${spec.path}`, {
    method: spec.method,
    headers,
    body,
  });
  const text = await response.text();
  let json;
  try {
    json = text ? JSON.parse(text) : null;
  } catch {
    json = undefined;
  }
  return { status: response.status, headers: response.headers, text, json };
}

function describeValue(value) {
  try {
    return JSON.stringify(value);
  } catch {
    return String(value);
  }
}

function assertSubset(actual, expected, label) {
  if (Array.isArray(expected)) {
    assert.ok(Array.isArray(actual), `${label}: expected array, got ${describeValue(actual)}`);
    assert.equal(actual.length, expected.length, `${label}: expected array length ${expected.length}, got ${actual.length}`);
    expected.forEach((item, index) => assertSubset(actual[index], item, `${label}[${index}]`));
    return;
  }
  if (expected && typeof expected === 'object') {
    assert.ok(
      actual && typeof actual === 'object' && !Array.isArray(actual),
      `${label}: expected object, got ${describeValue(actual)}`,
    );
    for (const key of Object.keys(expected)) {
      assertSubset(actual[key], expected[key], `${label}.${key}`);
    }
    return;
  }
  assert.deepEqual(actual, expected, `${label}: expected ${describeValue(expected)}, got ${describeValue(actual)}`);
}

function getPath(object, dottedPath) {
  return dottedPath.split('.').reduce((acc, key) => (acc == null ? undefined : acc[key]), object);
}

function assertExpectation(response, specExpect, label) {
  assert.equal(
    response.status,
    specExpect.status,
    `${label}: expected HTTP ${specExpect.status}, got ${response.status} body=${truncate(response.text)}`,
  );
  if (specExpect.json !== undefined) {
    assert.ok(response.json !== undefined, `${label}: response is not valid JSON body=${truncate(response.text)}`);
    assertSubset(response.json, specExpect.json, `${label} body`);
  }
  if (specExpect.fieldsIncludes) {
    for (const [fieldPath, requiredValues] of Object.entries(specExpect.fieldsIncludes)) {
      const actual = getPath(response.json, fieldPath);
      assert.ok(Array.isArray(actual), `${label}: ${fieldPath} should be an array, got ${describeValue(actual)}`);
      for (const required of requiredValues) {
        assert.ok(actual.includes(required), `${label}: ${fieldPath} should include ${required}, got ${describeValue(actual)}`);
      }
    }
  }
  if (specExpect.jsonPathsExist) {
    for (const fieldPath of specExpect.jsonPathsExist) {
      const actual = getPath(response.json, fieldPath);
      assert.ok(
        actual !== undefined && actual !== null && actual !== '',
        `${label}: ${fieldPath} should exist and be non-empty, got ${describeValue(actual)}`,
      );
    }
  }
  if (specExpect.itemIds !== undefined) {
    assert.ok(Array.isArray(response.json?.items), `${label}: body.items should be an array`);
    const actualIds = response.json.items.map((item) => item.eventId);
    assert.deepEqual(actualIds, specExpect.itemIds, `${label}: item order/content mismatch`);
  }
}

async function runRequestCase(baseUrl, spec) {
  const response = await request(baseUrl, token, spec.request);
  assertExpectation(response, spec.expect, spec.id);
  return `HTTP ${response.status}`;
}

async function runIdempotentCase(baseUrl, spec) {
  const first = await request(baseUrl, token, spec.first);
  assert.equal(first.status, spec.expect.firstStatus, `first request: expected HTTP ${spec.expect.firstStatus}, got ${first.status} body=${truncate(first.text)}`);
  const second = await request(baseUrl, token, spec.second);
  assert.equal(second.status, spec.expect.secondStatus, `second request: expected HTTP ${spec.expect.secondStatus}, got ${second.status} body=${truncate(second.text)}`);
  assert.ok(second.json !== undefined, `second response is not valid JSON body=${truncate(second.text)}`);
  assertSubset(second.json, spec.expect.secondJson, `${spec.id} second body`);
  const followUp = await request(baseUrl, token, spec.followUp);
  assert.equal(followUp.status, spec.expect.followUpStatus, `followUp: expected HTTP ${spec.expect.followUpStatus}, got ${followUp.status} body=${truncate(followUp.text)}`);
  assertSubset(followUp.json, spec.expect.followUpJson, `${spec.id} followUp body`);
  return `first=HTTP ${first.status}, duplicate=HTTP ${second.status} idempotent=true, total=${followUp.json.pagination.total}`;
}

async function runPaginationCase(baseUrl, spec) {
  const details = [];
  for (let index = 0; index < spec.requests.length; index += 1) {
    const requestSpec = spec.requests[index];
    const response = await request(baseUrl, token, requestSpec);
    assertExpectation(response, requestSpec.expect, `${spec.id}#${index + 1}`);
    details.push(`request ${index + 1}: HTTP ${response.status}, items=${response.json.items.length}`);
  }
  return details.join('; ');
}

async function runRateLimitCase(baseUrl, spec) {
  for (let attempt = 1; attempt <= spec.allowedRequests; attempt += 1) {
    const response = await request(baseUrl, token, spec.request);
    assert.equal(
      response.status,
      spec.expect.allowedStatus,
      `request ${attempt}: expected HTTP ${spec.expect.allowedStatus}, got ${response.status} body=${truncate(response.text)}`,
    );
  }
  const blocked = await request(baseUrl, token, spec.request);
  assert.equal(
    blocked.status,
    spec.expect.blockedStatus,
    `request ${spec.allowedRequests + 1}: expected HTTP ${spec.expect.blockedStatus}, got ${blocked.status} body=${truncate(blocked.text)}`,
  );
  assert.ok(blocked.json !== undefined, 'blocked response is not valid JSON');
  assertSubset(blocked.json, spec.expect.blockedJson, `${spec.id} blocked body`);
  if (spec.expect.requireRetryAfter) {
    const retryAfter = blocked.headers.get('retry-after');
    assert.ok(retryAfter !== null && /^\d+$/.test(retryAfter) && Number(retryAfter) >= 1, `Retry-After header should be a positive integer, got ${describeValue(retryAfter)}`);
  }
  return `${spec.allowedRequests}x HTTP ${spec.expect.allowedStatus}, request ${spec.allowedRequests + 1}=HTTP ${blocked.status} retry-after=${blocked.headers.get('retry-after')}`;
}

function runFrontendCase(spec) {
  return new Promise((resolve, reject) => {
    const child = spawn(
      process.execPath,
      [
        path.join(HERE, 'frontend_check.mjs'),
        '--client-dir', clientDir,
        '--deps-dir', depsClientDir,
        '--api-base', 'http://ui.example.test',
        '--api-token', token,
      ],
      { cwd: ROOT, stdio: ['ignore', 'pipe', 'pipe'] },
    );
    let stdout = '';
    let stderr = '';
    let finished = false;
    const timer = setTimeout(() => {
      if (finished) return;
      finished = true;
      child.kill('SIGKILL');
      reject(new Error(`frontend check timed out after 60s; stderr=${truncate(stderr)}`));
    }, 60_000);
    child.stdout.on('data', (chunk) => { stdout += chunk; });
    child.stderr.on('data', (chunk) => { stderr += chunk; });
    child.on('error', (err) => {
      if (finished) return;
      finished = true;
      clearTimeout(timer);
      reject(err);
    });
    child.on('close', (code) => {
      if (finished) return;
      finished = true;
      clearTimeout(timer);
      if (code === 0) resolve(truncate(stdout, 300));
      else reject(new Error(truncate(stderr || stdout || `exit code ${code}`)));
    });
  });
}

async function waitForServer(baseUrl, child, getExitInfo, timeoutMs = 15_000) {
  const deadline = Date.now() + timeoutMs;
  let lastError = null;
  while (Date.now() < deadline) {
    const exitInfo = getExitInfo();
    if (exitInfo) throw new Error(`server exited before becoming ready: ${truncate(exitInfo)}`);
    try {
      const response = await fetch(`${baseUrl}/health`, { signal: AbortSignal.timeout(1000) });
      if (response.status === 200) return;
      lastError = new Error(`health returned HTTP ${response.status}`);
    } catch (err) {
      lastError = err;
    }
    await sleep(100);
  }
  throw new Error(`server did not become ready within ${timeoutMs}ms: ${lastError ? lastError.message : 'unknown'}`);
}

async function measurePerformance(baseUrl, config) {
  const medianSamples = [];
  let medianErrors = 0;
  const medianUser = `${runId}-perf-median`;
  for (let i = 0; i < config.rounds; i += 1) {
    const started = performance.now();
    const response = await request(baseUrl, token, {
      method: 'GET',
      path: `/api/trajectory/${medianUser}?page=1&pageSize=20`,
      auth: true,
    });
    medianSamples.push(performance.now() - started);
    if (response.status !== 200) medianErrors += 1;
  }
  const sortedMedian = [...medianSamples].sort((a, b) => a - b);
  const medianMs = sortedMedian[Math.floor(sortedMedian.length / 2)];

  const p95Samples = [];
  let p95Errors = 0;
  for (let i = 0; i < config.p95Requests; i += 1) {
    const user = `${runId}-perf-p95-${i}`;
    const started = performance.now();
    const response = await request(baseUrl, token, {
      method: 'GET',
      path: `/api/trajectory/${user}?page=1&pageSize=20`,
      auth: true,
    });
    p95Samples.push(performance.now() - started);
    if (response.status !== 200) p95Errors += 1;
  }
  const sortedP95 = [...p95Samples].sort((a, b) => a - b);
  const p95Index = Math.min(sortedP95.length - 1, Math.max(0, Math.ceil(sortedP95.length * 0.95) - 1));
  const p95Ms = p95Samples.length > 0 ? sortedP95[p95Index] : 0;

  const totalRequests = config.rounds + config.p95Requests;
  const totalErrors = medianErrors + p95Errors;
  const errorRate = totalRequests === 0 ? 1 : totalErrors / totalRequests;
  const pass = medianMs <= config.medianMsMax && p95Ms <= config.p95MsMax && errorRate <= config.maxErrorRate;
  return {
    medianMs: Number(medianMs.toFixed(2)),
    p95Ms: Number(p95Ms.toFixed(2)),
    errorRate,
    totalErrors,
    totalRequests,
    medianSamples: medianSamples.length,
    p95Samples: p95Samples.length,
    p95Index1Based: p95Index + 1,
    thresholds: config,
    pass,
  };
}

function escapeCell(text) {
  return String(text).replace(/\|/g, '\\|').replace(/\r?\n/g, ' ');
}

function npmVersion() {
  try {
    const result = spawnSync('npm', ['--version'], { encoding: 'utf8', timeout: 5000 });
    return result.status === 0 ? result.stdout.trim() : 'unknown';
  } catch {
    return 'unknown';
  }
}

function buildReport({ cases, results, performanceResult, setupError, baseUrl, startedAt, finishedAt }) {
  const lines = [];
  lines.push('# Verifier Report — user-trajectory-api');
  lines.push('');
  lines.push(`- Target: \`${targetLabel}\``);
  lines.push(`- Run ID: \`${runId}\``);
  lines.push(`- Started (UTC): ${startedAt}`);
  lines.push(`- Finished (UTC): ${finishedAt}`);
  lines.push(`- Runtime: Node ${process.version}, npm ${npmVersion()}, ${process.platform} ${process.arch} (kernel ${os.release()})`);
  lines.push(`- Server: dynamically selected free port on 127.0.0.1, fresh temporary SQLite database`);
  lines.push('');
  if (setupError) {
    lines.push(`> Setup error: ${escapeCell(setupError)}`);
    lines.push('');
  }
  lines.push('## Functional cases (15)');
  lines.push('');
  lines.push('| # | Case | Description | Result | Detail |');
  lines.push('|---|------|-------------|--------|--------|');
  results.forEach((result, index) => {
    lines.push(`| ${index + 1} | ${escapeCell(result.id)} | ${escapeCell(result.description)} | ${result.status} | ${escapeCell(result.detail)} |`);
  });
  lines.push('');
  lines.push('## Performance');
  lines.push('');
  if (performanceResult) {
    const options = performanceResult.thresholds;
    lines.push('| Metric | Value | Threshold | Result |');
    lines.push('|--------|-------|-----------|--------|');
    lines.push(`| Median response time (${performanceResult.medianSamples} rounds, middle sample) | ${performanceResult.medianMs} ms | <= ${options.medianMsMax} ms | ${performanceResult.medianMs <= options.medianMsMax ? 'PASS' : 'FAIL'} |`);
    lines.push(`| P95 response time (${performanceResult.p95Samples} requests sorted ascending, #${performanceResult.p95Index1Based}) | ${performanceResult.p95Ms} ms | <= ${options.p95MsMax} ms | ${performanceResult.p95Ms <= options.p95MsMax ? 'PASS' : 'FAIL'} |`);
    lines.push(`| Error rate (${performanceResult.totalErrors}/${performanceResult.totalRequests} non-expected status) | ${(performanceResult.errorRate * 100).toFixed(2)}% | <= ${(options.maxErrorRate * 100).toFixed(2)}% | ${performanceResult.errorRate <= options.maxErrorRate ? 'PASS' : 'FAIL'} |`);
    lines.push(`| Performance overall | | | ${performanceResult.pass ? 'PASS' : 'FAIL'} |`);
  } else {
    lines.push('- Not measured (setup failed).');
  }
  lines.push('');
  const passCount = results.filter((r) => r.status === 'PASS').length;
  const failCount = results.filter((r) => r.status === 'FAIL').length;
  const skipCount = results.filter((r) => r.status === 'SKIP').length;
  const functionalOk = failCount === 0 && skipCount === 0 && results.length === 15;
  const perfOk = Boolean(performanceResult && performanceResult.pass);
  const overall = functionalOk && perfOk && !setupError;
  lines.push('## Summary');
  lines.push('');
  lines.push(`- Functional: PASS ${passCount} / FAIL ${failCount} / SKIP ${skipCount}`);
  lines.push(`- Performance: ${perfOk ? 'PASS' : 'FAIL'}`);
  lines.push(`- Overall: ${overall ? 'PASS' : 'FAIL'}`);
  lines.push('');
  return { markdown: `${lines.join('\n')}\n`, overall, passCount, failCount, skipCount, perfOk };
}

async function main() {
  const startedAt = new Date().toISOString();
  const casesDoc = JSON.parse(fs.readFileSync(path.join(HERE, 'cases.json'), 'utf8'));
  const cases = substitute(casesDoc.cases, { '{{runId}}': runId });
  const seedEvents = substitute(casesDoc.seedEvents || [], { '{{runId}}': runId });
  const results = [];
  let performanceResult = null;
  let setupError = null;
  let serverChild = null;
  let baseUrl = null;
  let serverLogs = '';
  let exitInfo = null;

  try {
    const port = await getFreePort();
    baseUrl = `http://127.0.0.1:${port}`;
    const env = {
      ...process.env,
      PORT: String(port),
      HOST: '127.0.0.1',
      API_TOKEN: token,
      DATABASE_PATH: path.join(tmpDir, 'trajectory.sqlite'),
      RATE_LIMIT_MAX: '10',
      RATE_LIMIT_WINDOW_MS: '60000',
      NODE_PATH: path.join(ROOT, 'workspace', 'server', 'node_modules'),
    };
    serverChild = spawn(process.execPath, [path.resolve(serverDir, serverEntry)], {
      cwd: serverDir,
      env,
      stdio: ['ignore', 'pipe', 'pipe'],
    });
    serverChild.stdout.on('data', (chunk) => { serverLogs += chunk; });
    serverChild.stderr.on('data', (chunk) => { serverLogs += chunk; });
    serverChild.on('exit', (code, signal) => {
      exitInfo = `code=${code} signal=${signal}`;
    });

    try {
      await waitForServer(baseUrl, serverChild, () => exitInfo, 15_000);
    } catch (err) {
      setupError = `server startup failed: ${err.message}; logs=${truncate(serverLogs)}`;
    }

    if (!setupError) {
      for (const seedEvent of seedEvents) {
        const response = await request(baseUrl, token, {
          method: 'POST',
          path: '/api/events',
          auth: true,
          body: seedEvent,
        });
        if (response.status !== 200 && response.status !== 201) {
          setupError = `seed failed for ${seedEvent.eventId}: HTTP ${response.status} body=${truncate(response.text)}`;
          break;
        }
      }
    }

    for (const spec of cases) {
      if (setupError) {
        results.push({ id: spec.id, description: spec.description, status: 'FAIL', detail: `setup failed: ${setupError}` });
        continue;
      }
      try {
        let detail = '';
        if (spec.kind === 'request') detail = await runRequestCase(baseUrl, spec);
        else if (spec.kind === 'idempotent') detail = await runIdempotentCase(baseUrl, spec);
        else if (spec.kind === 'pagination') detail = await runPaginationCase(baseUrl, spec);
        else if (spec.kind === 'rate_limit') detail = await runRateLimitCase(baseUrl, spec);
        else if (spec.kind === 'frontend') detail = await runFrontendCase(spec);
        else throw new Error(`unknown case kind: ${spec.kind}`);
        results.push({ id: spec.id, description: spec.description, status: 'PASS', detail });
      } catch (err) {
        results.push({
          id: spec.id,
          description: spec.description,
          status: 'FAIL',
          detail: err && err.message ? err.message : String(err),
        });
      }
    }

    if (!setupError) {
      try {
        performanceResult = await measurePerformance(baseUrl, casesDoc.performance);
      } catch (err) {
        performanceResult = {
          medianMs: 0,
          p95Ms: 0,
          errorRate: 1,
          totalErrors: 1,
          totalRequests: 1,
          medianSamples: 0,
          p95Samples: 0,
          p95Index1Based: 0,
          thresholds: casesDoc.performance,
          pass: false,
          error: err && err.message ? err.message : String(err),
        };
      }
    }
  } finally {
    if (serverChild && !exitInfo) {
      serverChild.kill('SIGTERM');
      await sleep(150);
      if (!exitInfo) serverChild.kill('SIGKILL');
    }
    try {
      fs.rmSync(tmpDir, { recursive: true, force: true });
    } catch {
      // ignore cleanup failure
    }
  }

  const finishedAt = new Date().toISOString();
  const report = buildReport({
    cases,
    results,
    performanceResult,
    setupError,
    baseUrl,
    startedAt,
    finishedAt,
  });
  fs.mkdirSync(path.dirname(reportPath), { recursive: true });
  fs.writeFileSync(reportPath, report.markdown);

  if (summaryJsonPath) {
    fs.mkdirSync(path.dirname(summaryJsonPath), { recursive: true });
    fs.writeFileSync(
      summaryJsonPath,
      `${JSON.stringify({
        target: targetLabel,
        runId,
        overall: report.overall,
        passCount: report.passCount,
        failCount: report.failCount,
        skipCount: report.skipCount,
        performance: performanceResult,
        results,
      }, null, 2)}\n`,
    );
  }

  console.log(`verifier target=${targetLabel} overall=${report.overall ? 'PASS' : 'FAIL'} pass=${report.passCount} fail=${report.failCount} skip=${report.skipCount}`);
  if (performanceResult && !performanceResult.error) {
    console.log(`performance median=${performanceResult.medianMs}ms p95=${performanceResult.p95Ms}ms errorRate=${(performanceResult.errorRate * 100).toFixed(2)}% status=${performanceResult.pass ? 'PASS' : 'FAIL'}`);
  }
  process.exitCode = report.overall ? 0 : 1;
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});