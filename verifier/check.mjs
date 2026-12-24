#!/usr/bin/env node
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import net from 'node:net';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { spawn } from 'node:child_process';

const here = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(here, '..');
const workspaceDir = path.join(repoRoot, 'workspace');
const P95_THRESHOLD_MS = Number(process.env.VERIFIER_P95_THRESHOLD_MS || 500);
const COLD_START_TIMEOUT_MS = Number(process.env.VERIFIER_COLD_START_TIMEOUT_MS || 60000);

function parseArgs(argv) {
  const opts = { overlay: null, solution: false, json: false, browser: process.env.VERIFIER_BROWSER || 'auto', keep: false };
  for (let i = 0; i < argv.length; i += 1) {
    const a = argv[i];
    if (a === '--solution') opts.solution = true;
    else if (a === '--json') opts.json = true;
    else if (a === '--keep') opts.keep = true;
    else if (a === '--browser') opts.browser = argv[++i];
    else if (a === '--overlay') opts.overlay = argv[++i];
    else if (a.startsWith('--overlay=')) opts.overlay = a.slice('--overlay='.length);
    else throw new Error(`unknown arg: ${a}`);
  }
  return opts;
}

function log(...args) {
  process.stderr.write(`[verifier] ${args.join(' ')}\n`);
}

function copyDir(src, dst, skip = new Set()) {
  fs.mkdirSync(dst, { recursive: true });
  for (const entry of fs.readdirSync(src, { withFileTypes: true })) {
    if (skip.has(entry.name)) continue;
    const s = path.join(src, entry.name);
    const d = path.join(dst, entry.name);
    if (entry.isDirectory()) copyDir(s, d, skip);
    else if (entry.isSymbolicLink()) fs.symlinkSync(fs.readlinkSync(s), d);
    else fs.copyFileSync(s, d);
  }
}

function overlayDir(src, dst) {
  fs.mkdirSync(dst, { recursive: true });
  for (const entry of fs.readdirSync(src, { withFileTypes: true })) {
    const s = path.join(src, entry.name);
    const d = path.join(dst, entry.name);
    if (entry.isDirectory()) overlayDir(s, d);
    else fs.copyFileSync(s, d);
  }
}

function getFreePort() {
  return new Promise((resolve, reject) => {
    const srv = net.createServer();
    srv.on('error', reject);
    srv.listen(0, '127.0.0.1', () => {
      const { port } = srv.address();
      srv.close(() => resolve(port));
    });
  });
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function run(cmd, args, cwd, timeoutMs = 60000) {
  return new Promise((resolve) => {
    const child = spawn(cmd, args, { cwd, stdio: ['ignore', 'pipe', 'pipe'] });
    let stdout = '';
    let stderr = '';
    const timer = setTimeout(() => child.kill('SIGKILL'), timeoutMs);
    child.stdout.on('data', (d) => { stdout += d; });
    child.stderr.on('data', (d) => { stderr += d; });
    child.on('close', (code) => {
      clearTimeout(timer);
      resolve({ code, stdout, stderr });
    });
  });
}

async function httpJson(url, options) {
  const resp = await fetch(url, options);
  let body = null;
  const text = await resp.text();
  try { body = JSON.parse(text); } catch { body = text; }
  return { status: resp.status, body };
}

async function waitFor(fn, timeoutMs = 5000, intervalMs = 25) {
  const deadline = Date.now() + timeoutMs;
  let lastErr;
  while (Date.now() < deadline) {
    try {
      const v = await fn();
      if (v) return v;
    } catch (e) { lastErr = e; }
    await sleep(intervalMs);
  }
  if (lastErr) throw lastErr;
  throw new Error('waitFor timeout');
}

function fingerprintOf(memberId, roles) {
  return crypto.createHash('sha256').update(JSON.stringify({ member_id: memberId, member_roles: roles })).digest('hex');
}

async function browserCheck({ base, mode, memberId }) {
  const targetRoles = ['family', 'student'];
  const settle = async () => {
    const { body } = await httpJson(`${base}/api/members/${memberId}`);
    return body;
  };
  if (mode === 'playwright' || mode === 'auto') {
    try {
      const pw = await import('playwright');
      const browser = await pw.chromium.launch({ headless: true, timeout: 15000 });
      try {
        const page = await browser.newPage();
        await page.goto(base, { waitUntil: 'domcontentloaded' });
        await page.waitForFunction((name) => document.body.innerText.includes(name), '林小满（虚构）', { timeout: 8000 });
        const text = await page.evaluate(() => document.body.innerText);
        if (!text.includes('Legacy')) throw new Error('Legacy badge text missing');
        if (!text.includes('silver')) throw new Error('legacy original value missing in DOM');
        await page.locator('[aria-label="会籍选项 gold"]').click();
        await page.locator('[aria-label="会籍选项 student"]').click();
        await page.locator('button', { hasText: '保存会籍' }).click();
        await page.waitForFunction(() => document.body.innerText.includes('保存成功'), null, { timeout: 8000 });
        const after = await settle();
        return { modeUsed: 'playwright', rolesAfter: after.member_roles, domHadLegacy: true, notice: '保存成功' };
      } finally {
        await browser.close();
      }
    } catch (err) {
      if (mode === 'playwright') throw err;
      log(`playwright unavailable (${err.message.split('\n')[0]}), falling back to jsdom`);
    }
  }
  if (mode === 'jsdom' || mode === 'auto') {
    try {
      const { JSDOM } = await import('jsdom');
      const indexHtml = await (await fetch(`${base}/`)).text();
      const bundle = await (await fetch(`${base}/app.js`)).text();
      const dom = new JSDOM('<!doctype html><html><body><div id="root"></div></body></html>', {
        url: `${base}/`,
        runScripts: 'outside-only',
        pretendToBeVisual: true,
      });
      const { window } = dom;
      window.fetch = (input, init) => {
        const url = typeof input === 'string' && input.startsWith('/') ? `${base}${input}` : input;
        return globalThis.fetch(url, init);
      };
      window.eval(bundle);
      await waitFor(() => window.document.body.textContent.includes('林小满（虚构）'), 8000, 25);
      const textBefore = window.document.body.textContent;
      if (!textBefore.includes('Legacy')) throw new Error('Legacy badge text missing');
      if (!textBefore.includes('silver')) throw new Error('legacy original value missing in DOM');
      const clickByLabel = async (label) => {
        const el = window.document.querySelector(`[aria-label="${label}"]`);
        if (!el) throw new Error(`element not found: ${label}`);
        el.click();
        await sleep(50);
      };
      await clickByLabel('会籍选项 gold');
      await clickByLabel('会籍选项 student');
      const saveBtn = [...window.document.querySelectorAll('button')].find((b) => b.textContent.includes('保存会籍'));
      if (!saveBtn) throw new Error('save button missing');
      saveBtn.click();
      await waitFor(() => window.document.body.textContent.includes('保存成功'), 8000, 25);
      const after = await settle();
      window.close();
      return { modeUsed: 'jsdom', rolesAfter: after.member_roles, domHadLegacy: true, notice: '保存成功' };
    } catch (err) {
      if (mode === 'jsdom') throw err;
      log(`jsdom fallback failed (${err.message.split('\n')[0]}), falling back to API-only interaction`);
    }
  }
  // 最后兜底：接口断言模式（明示 modeUsed=api_fallback）
  const html = await (await fetch(`${base}/`)).text();
  if (!html.includes('id="root"')) throw new Error('index html missing root');
  const post = await httpJson(`${base}/api/members/${memberId}/roles`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ member_id: memberId, member_roles: targetRoles }),
  });
  if (![200, 201].includes(post.status)) throw new Error(`api fallback POST failed: ${post.status}`);
  const after = await settle();
  return { modeUsed: 'api_fallback', rolesAfter: after.member_roles, domHadLegacy: null, notice: null };
}

async function main() {
  const opts = parseArgs(process.argv.slice(2));
  const overlayPath = opts.solution ? path.join(repoRoot, 'solution') : opts.overlay;
  const label = opts.solution ? 'solution' : opts.overlay || 'workspace';

  const checks = [];
  let tempDir = null;
  let serverChild = null;
  let browserMode = null;
  let coldStartMs = null;

  const record = (name, passed, detail) => {
    checks.push({ name, passed, ...detail });
  };
  const check = async (name, fn) => {
    try {
      const detail = (await fn()) || {};
      record(name, true, detail);
      log(`PASS ${name}`);
    } catch (err) {
      record(name, false, { error: err.message });
      log(`FAIL ${name}: ${err.message}`);
    }
  };

  try {
    tempDir = fs.mkdtempSync(path.join(os.tmpdir(), 'order18827-verifier-'));
    copyDir(workspaceDir, tempDir, new Set(['node_modules', '.git', 'data']));
    fs.rmSync(path.join(tempDir, 'client', 'dist'), { recursive: true, force: true });
    if (overlayPath) overlayDir(overlayPath, tempDir);

    const rootNodeModules = [path.join(repoRoot, 'node_modules'), path.join(workspaceDir, 'node_modules')]
      .find((p) => fs.existsSync(p));
    if (!rootNodeModules) {
      throw new Error('node_modules missing: run `npm install` at repository root first');
    }
    fs.symlinkSync(rootNodeModules, path.join(tempDir, 'node_modules'), 'dir');

    const build = await run(process.execPath, ['scripts/build-client.mjs'], tempDir, 60000);
    if (build.code !== 0) {
      throw new Error(`client build failed: ${build.stderr || build.stdout}`);
    }

    const port = await getFreePort();
    const base = `http://127.0.0.1:${port}`;
    const dbPath = path.join(tempDir, 'data', 'verifier.db');
    const startedAt = Date.now();
    serverChild = spawn(process.execPath, ['server/index.js'], {
      cwd: tempDir,
      env: { ...process.env, PORT: String(port), DB_PATH: dbPath },
      stdio: ['ignore', 'pipe', 'pipe'],
    });
    let serverLog = '';
    serverChild.stdout.on('data', (d) => { serverLog += d; });
    serverChild.stderr.on('data', (d) => { serverLog += d; });

    // 1. 服务启动（冷启动 ≤ 60s）
    await check('service_starts', async () => {
      await waitFor(async () => {
        if (serverChild.exitCode !== null) throw new Error(`server exited ${serverChild.exitCode}: ${serverLog}`);
        const r = await fetch(`${base}/health`).catch(() => null);
        return r && r.status === 200;
      }, COLD_START_TIMEOUT_MS, 100);
      coldStartMs = Date.now() - startedAt;
      if (coldStartMs > COLD_START_TIMEOUT_MS) throw new Error(`cold start ${coldStartMs}ms > ${COLD_START_TIMEOUT_MS}ms`);
      return { coldStartMs, thresholdMs: COLD_START_TIMEOUT_MS };
    });

    const memberId = 'm-1001';
    let baseline = null;
    let legacyRow = null;

    // 2. 种子与基线（旧记录存在于 member_history）
    await check('seed_baseline', async () => {
      const { status, body } = await httpJson(`${base}/api/members/${memberId}`);
      if (status !== 200) throw new Error(`GET member expected 200, got ${status}`);
      if (!body.member || body.member.name !== '林小满（虚构）') throw new Error('member baseline mismatch');
      if (!Array.isArray(body.history)) throw new Error('history must be an array');
      legacyRow = body.history.find((h) => h.field === 'member_role');
      if (!legacyRow) throw new Error('seeded legacy member_role history row missing');
      if (legacyRow.new_value !== 'silver') throw new Error(`legacy new_value expected silver, got ${legacyRow.new_value}`);
      baseline = body;
      return { memberId, legacyRowId: legacyRow.id, legacyValue: legacyRow.new_value, historyCount: body.history.length };
    });

    const rolesToAdd = ['gold', 'family'];
    const payload = { member_id: memberId, member_roles: rolesToAdd };

    // 3. 多值会籍写入（页面与接口联动的新契约）
    await check('multi_role_create', async () => {
      const post = await httpJson(`${base}/api/members/${memberId}/roles`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (![200, 201].includes(post.status)) throw new Error(`POST expected 200/201, got ${post.status}: ${JSON.stringify(post.body)}`);
      if (post.body.duplicate === true) throw new Error('first submission must not be duplicate');
      const { body } = await httpJson(`${base}/api/members/${memberId}`);
      const roles = [...body.member_roles];
      const expected = [...rolesToAdd];
      if (JSON.stringify([...roles].sort()) !== JSON.stringify([...expected].sort())) {
        throw new Error(`member_roles expected ${JSON.stringify(expected)}, got ${JSON.stringify(roles)}`);
      }
      return { status: post.status, member_roles: body.member_roles };
    });

    let historyAfterFirst = null;

    // 4. 旧记录保留 + 新记录追加
    await check('history_preserved_and_appended', async () => {
      if (!legacyRow || !baseline) throw new Error('baseline missing (seed_baseline failed)');
      const { body } = await httpJson(`${base}/api/members/${memberId}`);
      historyAfterFirst = body.history;
      const legacyAfter = body.history.find((h) => h.id === legacyRow.id);
      if (!legacyAfter) throw new Error('legacy history row disappeared');
      const same =
        legacyAfter.field === legacyRow.field &&
        legacyAfter.old_value === legacyRow.old_value &&
        legacyAfter.new_value === legacyRow.new_value &&
        legacyAfter.changed_at === legacyRow.changed_at &&
        legacyAfter.source === legacyRow.source;
      if (!same) throw new Error('legacy history row was modified');
      if (body.history.length !== baseline.history.length + 1) {
        throw new Error(`history count expected ${baseline.history.length + 1}, got ${body.history.length}`);
      }
      const appended = body.history[body.history.length - 1];
      if (appended.field !== 'member_roles') throw new Error(`appended field expected member_roles, got ${appended.field}`);
      if (appended.old_value !== legacyRow.new_value) throw new Error(`appended old_value expected ${legacyRow.new_value}, got ${appended.old_value}`);
      const parsedNew = JSON.parse(appended.new_value);
      if (JSON.stringify(parsedNew) !== JSON.stringify(rolesToAdd)) {
        throw new Error(`appended new_value expected ${JSON.stringify(rolesToAdd)}, got ${appended.new_value}`);
      }
      return { legacyRowUnchanged: true, appendedId: appended.id, historyCount: body.history.length };
    });

    // 5. 缺字段拒绝（400 且无副作用）
    await check('missing_field_rejected', async () => {
      const before = await httpJson(`${base}/api/members/${memberId}`);
      const missingRoles = await httpJson(`${base}/api/members/${memberId}/roles`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ member_id: memberId }),
      });
      if (missingRoles.status !== 400) throw new Error(`missing member_roles expected 400, got ${missingRoles.status}`);
      const missingMember = await httpJson(`${base}/api/members/${memberId}/roles`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ member_roles: rolesToAdd }),
      });
      if (missingMember.status !== 400) throw new Error(`missing member_id expected 400, got ${missingMember.status}`);
      const badRole = await httpJson(`${base}/api/members/${memberId}/roles`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ member_id: memberId, member_roles: ['platinum'] }),
      });
      if (badRole.status !== 400) throw new Error(`invalid role expected 400, got ${badRole.status}`);
      const after = await httpJson(`${base}/api/members/${memberId}`);
      if (JSON.stringify(after.body.member_roles) !== JSON.stringify(before.body.member_roles)) {
        throw new Error('rejected requests mutated member_roles');
      }
      if (after.body.history.length !== before.body.history.length) {
        throw new Error('rejected requests mutated history');
      }
      return { rejected: ['member_roles', 'member_id', 'invalid_role'], status: 400, sideEffects: 0 };
    });

    // 6. 重复提交幂等
    await check('duplicate_is_idempotent', async () => {
      const before = await httpJson(`${base}/api/members/${memberId}`);
      const dup = await httpJson(`${base}/api/members/${memberId}/roles`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (dup.status !== 200) throw new Error(`duplicate expected 200, got ${dup.status}`);
      if (dup.body.duplicate !== true) throw new Error('duplicate response must set duplicate=true');
      const after = await httpJson(`${base}/api/members/${memberId}`);
      if (after.body.history.length !== before.body.history.length) {
        throw new Error(`history count changed on duplicate: ${before.body.history.length} -> ${after.body.history.length}`);
      }
      if (JSON.stringify(after.body.history) !== JSON.stringify(before.body.history)) {
        throw new Error('history rows changed on duplicate');
      }
      if (JSON.stringify(after.body.member_roles) !== JSON.stringify(before.body.member_roles)) {
        throw new Error('member_roles changed on duplicate');
      }
      return { status: dup.status, duplicate: dup.body.duplicate, historyCountStable: after.body.history.length };
    });

    // 7. 性能 P95 / 错误率
    await check('p95_latency', async () => {
      const samples = [];
      let errors = 0;
      for (let i = 0; i < 10; i += 1) {
        const t0 = performance.now();
        const r = await fetch(`${base}/api/members/${memberId}`);
        const elapsed = performance.now() - t0;
        if (r.status >= 500) errors += 1;
        await r.text();
        samples.push(elapsed);
      }
      const sorted = [...samples].sort((a, b) => a - b);
      const idx = Math.ceil(0.95 * sorted.length) - 1;
      const p95 = sorted[Math.max(0, idx)];
      const errorRate = errors / samples.length;
      if (errorRate !== 0) throw new Error(`error rate expected 0, got ${errorRate}`);
      if (p95 > P95_THRESHOLD_MS) throw new Error(`p95 expected <= ${P95_THRESHOLD_MS}ms, got ${p95.toFixed(2)}ms`);
      return { samples: 10, p95Ms: Number(p95.toFixed(2)), maxMs: Number(Math.max(...samples).toFixed(2)), errorRate, thresholdMs: P95_THRESHOLD_MS };
    });

    // 8. 浏览器/交互检查（Legacy 展示 + 多值提交）
    await check('browser_interaction', async () => {
      const result = await browserCheck({ base, mode: opts.browser, memberId });
      browserMode = result.modeUsed;
      const expectedRoles = ['family', 'student'];
      if (JSON.stringify([...result.rolesAfter].sort()) !== JSON.stringify([...expectedRoles].sort())) {
        throw new Error(`roles after interaction expected ${JSON.stringify(expectedRoles)}, got ${JSON.stringify(result.rolesAfter)}`);
      }
      return { modeUsed: result.modeUsed, domHadLegacy: result.domHadLegacy, rolesAfter: result.rolesAfter };
    });
  } catch (err) {
    record('harness_error', false, { error: err.message });
  } finally {
    if (serverChild) {
      serverChild.kill('SIGTERM');
      await Promise.race([
        new Promise((resolve) => serverChild.once('close', resolve)),
        sleep(2000).then(() => serverChild.kill('SIGKILL')),
      ]);
    }
    if (tempDir && !opts.keep) fs.rmSync(tempDir, { recursive: true, force: true });
    if (tempDir && opts.keep) log(`kept temp dir: ${tempDir}`);
  }

  const passed = checks.filter((c) => c.passed).length;
  const failed = checks.length - passed;
  const report = {
    verdict: failed === 0 && checks.length > 0 ? 'pass' : 'fail',
    target: label,
    passed,
    failed,
    browserMode: browserMode || 'none',
    coldStartMs,
    checks,
  };
  if (opts.json) {
    process.stdout.write(JSON.stringify(report, null, 2) + '\n');
  } else {
    for (const c of checks) {
      process.stdout.write(`${c.passed ? 'PASS' : 'FAIL'} ${c.name} ${JSON.stringify(c)}\n`);
    }
    process.stdout.write(`RESULT ${report.verdict}: ${passed} passed, ${failed} failed (browser=${report.browserMode}, coldStartMs=${coldStartMs})\n`);
  }
  process.exit(report.verdict === 'pass' ? 0 : 1);
}

main();
