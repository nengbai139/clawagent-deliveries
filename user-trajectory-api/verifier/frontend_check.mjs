#!/usr/bin/env node
/**
 * 前端交互断言（case c15）。
 *
 * 用客户端已安装的 esbuild 把目标 App.jsx 打成单文件 ESM，在 jsdom 中挂载 React，
 * 通过页面上的 data-testid 触发：
 *   1. 填写事件表单并点击提交 -> 断言 POST {VITE_API_BASE}/api/events、Bearer 头、请求体、成功后清空输入框
 *   2. 填写用户并点击查询 -> 断言 GET {VITE_API_BASE}/api/trajectory/:userId、结果渲染在 trajectory-results
 *   3. 接口返回 429 / 401 -> 断言 error-message 展示对应状态码
 *
 * 仅依赖目标 client 目录与 --deps-dir（workspace/client）里的 react/react-dom/esbuild/jsdom。
 */

import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';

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
const clientDir = path.resolve(args['client-dir'] || '');
const depsDir = path.resolve(args['deps-dir'] || '');
const apiBase = args['api-base'] || 'http://ui.example.test';
const apiToken = args['api-token'] || 'ui-token';
const appFile = path.join(clientDir, 'src', 'App.jsx');

if (!fs.existsSync(appFile)) {
  console.error(`FRONTEND CHECK FAIL: missing ${path.relative(process.cwd(), appFile) || appFile}`);
  process.exit(1);
}

const depsRequire = createRequire(path.join(depsDir, 'package.json'));
const { JSDOM } = depsRequire('jsdom');
const esbuild = depsRequire('esbuild');

const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'trajectory-ui-check-'));
const bundlePath = path.join(tmpDir, 'app-harness.mjs');

const harnessSource = `
import { createElement, act } from 'react';
import { createRoot } from 'react-dom/client';
import App from ${JSON.stringify(appFile)};
export { App, createElement, createRoot, act };
`;

const calls = [];
let scenario = 'ok';

function jsonResponse(status, body, headers = {}) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json', ...headers },
  });
}

globalThis.fetch = async (url, options = {}) => {
  const call = {
    url: String(url),
    method: (options.method || 'GET').toUpperCase(),
    headers: options.headers || {},
    body: options.body,
  };
  calls.push(call);
  const parsedUrl = new URL(call.url);

  if (call.method === 'POST' && parsedUrl.pathname === '/api/events') {
    let body = {};
    try { body = JSON.parse(call.body || '{}'); } catch { body = {}; }
    return jsonResponse(201, {
      event: {
        eventId: body.eventId || 'generated',
        userId: body.userId,
        eventType: body.eventType,
        timestamp: body.timestamp,
        receivedAt: '2026-02-01T10:00:00.000Z',
      },
      idempotent: false,
    });
  }

  const trajectoryMatch = /^\/api\/trajectory\/([^/]+)$/.exec(parsedUrl.pathname);
  if (call.method === 'GET' && trajectoryMatch) {
    const userId = decodeURIComponent(trajectoryMatch[1]);
    if (scenario === 'rate-limited') {
      return jsonResponse(429, { error: { code: 'rate_limited', retryAfterSeconds: 30 } }, { 'Retry-After': '30' });
    }
    if (scenario === 'unauthorized') {
      return jsonResponse(401, { error: { code: 'unauthorized', message: 'invalid token' } });
    }
    return jsonResponse(200, {
      userId,
      items: [
        {
          eventId: 'ui-evt-1',
          userId,
          eventType: 'click',
          timestamp: '2026-02-01T10:00:00.000Z',
          receivedAt: '2026-02-01T10:00:01.000Z',
        },
      ],
      pagination: { page: 1, pageSize: 20, total: 1, totalPages: 1, hasNext: false },
    });
  }

  return jsonResponse(404, { error: { code: 'not_found' } });
};

function headerValue(call, name) {
  const headers = call.headers;
  if (!headers) return undefined;
  if (typeof headers.get === 'function') return headers.get(name) ?? undefined;
  if (Array.isArray(headers)) {
    const pair = headers.find(([key]) => String(key).toLowerCase() === name);
    return pair ? pair[1] : undefined;
  }
  const key = Object.keys(headers).find((k) => k.toLowerCase() === name);
  return key ? headers[key] : undefined;
}

async function run() {
  await esbuild.build({
    stdin: {
      contents: harnessSource,
      resolveDir: depsDir,
      sourcefile: 'harness.jsx',
      loader: 'jsx',
    },
    bundle: true,
    platform: 'node',
    format: 'esm',
    jsx: 'automatic',
    define: {
      'import.meta.env': JSON.stringify({ VITE_API_BASE: apiBase, VITE_API_TOKEN: apiToken }),
    },
    nodePaths: [path.join(depsDir, 'node_modules')],
    outfile: bundlePath,
    logLevel: 'silent',
  });

  const dom = new JSDOM('<!doctype html><html><body><div id="root"></div></body></html>', {
    url: 'http://localhost:5173/',
    pretendToBeVisual: true,
  });
  const { window } = dom;
  globalThis.window = window;
  globalThis.document = window.document;
  try {
    Object.defineProperty(globalThis, 'navigator', { value: window.navigator, configurable: true });
  } catch {
    globalThis.navigator = window.navigator;
  }
  for (const key of [
    'HTMLElement', 'HTMLInputElement', 'HTMLTextAreaElement', 'HTMLButtonElement',
    'Node', 'Event', 'MouseEvent', 'CustomEvent', 'MutationObserver',
  ]) {
    if (window[key] !== undefined) globalThis[key] = window[key];
  }
  globalThis.getComputedStyle = window.getComputedStyle.bind(window);
  globalThis.requestAnimationFrame = window.requestAnimationFrame.bind(window);
  globalThis.cancelAnimationFrame = window.cancelAnimationFrame.bind(window);
  globalThis.IS_REACT_ACT_ENVIRONMENT = true;

  const mod = await import(pathToFileURL(bundlePath).href);
  const { App, createElement, createRoot, act } = mod;

  async function tick(waitMs = 0) {
    await act(async () => {
      await Promise.resolve();
      if (waitMs > 0) await new Promise((resolve) => setTimeout(resolve, waitMs));
    });
  }

  async function waitFor(predicate, label, timeoutMs = 4000) {
    const deadline = Date.now() + timeoutMs;
    while (Date.now() < deadline) {
      await tick(5);
      try {
        if (predicate()) return;
      } catch {
        // keep waiting
      }
    }
    const errorText = window.document.querySelector('[data-testid="error-message"]')?.textContent || '';
    throw new Error(
      `timed out waiting for ${label} (fetch calls=${calls.length}, errorText=${JSON.stringify(errorText)})`,
    );
  }

  function query(testId) {
    const element = window.document.querySelector(`[data-testid="${testId}"]`);
    assert.ok(element, `missing element [data-testid="${testId}"]`);
    return element;
  }

  async function setInput(testId, value) {
    const element = query(testId);
    const proto = element instanceof window.HTMLTextAreaElement
      ? window.HTMLTextAreaElement.prototype
      : window.HTMLInputElement.prototype;
    const setter = Object.getOwnPropertyDescriptor(proto, 'value').set;
    await act(async () => {
      setter.call(element, value);
      element.dispatchEvent(new window.Event('input', { bubbles: true }));
      element.dispatchEvent(new window.Event('change', { bubbles: true }));
    });
  }

  async function click(testId) {
    const element = query(testId);
    await act(async () => {
      element.click();
    });
  }

  const root = createRoot(window.document.getElementById('root'));
  await act(async () => {
    root.render(createElement(App));
  });

  // 1) 事件上报表单
  await setInput('event-event-id', 'ui-evt-1');
  await setInput('event-user-id', 'ui-user');
  await setInput('event-event-type', 'click');
  await setInput('event-timestamp', '2026-02-01T10:00:00Z');
  await click('submit-event');

  await waitFor(() => calls.length >= 1, 'POST /api/events after submit');
  const submitCall = calls[0];
  assert.equal(submitCall.method, 'POST', 'submit should issue POST');
  const submitUrl = new URL(submitCall.url);
  assert.equal(submitUrl.origin, new URL(apiBase).origin, 'submit should target VITE_API_BASE');
  assert.equal(submitUrl.pathname, '/api/events', 'submit path should be /api/events');
  assert.equal(headerValue(submitCall, 'authorization'), `Bearer ${apiToken}`, 'submit should send Bearer token');
  assert.match(String(headerValue(submitCall, 'content-type') || ''), /application\/json/i, 'submit should send JSON content-type');
  const submitBody = JSON.parse(submitCall.body);
  assert.equal(submitBody.eventId, 'ui-evt-1');
  assert.equal(submitBody.userId, 'ui-user');
  assert.equal(submitBody.eventType, 'click');
  assert.equal(Date.parse(submitBody.timestamp), Date.parse('2026-02-01T10:00:00Z'));

  await waitFor(
    () => ['event-user-id', 'event-event-id', 'event-event-type', 'event-timestamp']
      .every((id) => query(id).value === ''),
    'event form cleared after successful submit',
  );

  // 2) 轨迹查询
  await setInput('trajectory-user-id', 'ui-user');
  await click('query-trajectory');
  await waitFor(() => calls.length >= 2, 'GET /api/trajectory after query');
  const queryCall = calls[1];
  assert.equal(queryCall.method, 'GET', 'query should issue GET');
  const queryUrl = new URL(queryCall.url);
  assert.equal(queryUrl.origin, new URL(apiBase).origin, 'query should target VITE_API_BASE');
  assert.equal(decodeURIComponent(queryUrl.pathname), '/api/trajectory/ui-user', 'query path should be /api/trajectory/:userId');
  assert.equal(headerValue(queryCall, 'authorization'), `Bearer ${apiToken}`, 'query should send Bearer token');

  await waitFor(
    () => {
      const results = query('trajectory-results');
      const items = results.querySelectorAll('[data-testid="trajectory-item"]');
      return items.length === 1 && results.textContent.includes('ui-evt-1');
    },
    'trajectory-results rendering item ui-evt-1',
  );

  // 3) 429 错误态展示状态码
  scenario = 'rate-limited';
  await click('query-trajectory');
  await waitFor(() => calls.length >= 3, 'third fetch call for 429 scenario');
  await waitFor(
    () => query('error-message').textContent.includes('429'),
    'error-message showing 429',
  );

  // 4) 401 错误态展示状态码
  scenario = 'unauthorized';
  await click('query-trajectory');
  await waitFor(() => calls.length >= 4, 'fourth fetch call for 401 scenario');
  await waitFor(
    () => query('error-message').textContent.includes('401'),
    'error-message showing 401',
  );

  await act(async () => root.unmount());
  dom.window.close();
  console.log(
    `FRONTEND CHECK PASS: calls=${calls.length} (POST /api/events, GET /api/trajectory/ui-user, 429, 401)`,
  );
}

function cleanup() {
  try { fs.rmSync(tmpDir, { recursive: true, force: true }); } catch { /* ignore */ }
}

run()
  .then(() => {
    cleanup();
    process.exit(0);
  })
  .catch((err) => {
    cleanup();
    console.error(`FRONTEND CHECK FAIL: ${err && err.message ? err.message : err}`);
    process.exit(1);
  });