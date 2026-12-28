#!/usr/bin/env node
'use strict';

const fs = require('fs');
const os = require('os');
const path = require('path');
const { runProbe, createCard, VERIFIER_DIR } = require('./common.cjs');

const TRUSTED_MOCK = path.join(VERIFIER_DIR, 'fixtures', 'mock', 'wx.request.mock.js');
const REQUIRED_FIELDS = ['orderId', 'skuName', 'qty', 'unitPrice', 'status'];

function main() {
  const targetArg = process.argv[2];
  if (!targetArg) {
    console.error('usage: functional_check.cjs <target-workspace-dir>');
    process.exitCode = 1;
    return;
  }
  const target = path.resolve(targetArg);
  const card = createCard('functional');

  const mockPresent = fs.existsSync(path.join(target, 'mock', 'wx.request.mock.js'));
  const requestPresent = fs.existsSync(path.join(target, 'utils', 'request.js'));
  const pagePresent = fs.existsSync(path.join(target, 'pages', 'order', 'order.js'));
  card.add(
    'files.required_present',
    mockPresent && requestPresent && pagePresent,
    `mock=${mockPresent} request=${requestPresent} page=${pagePresent}`
  );
  if (!mockPresent || !requestPresent || !pagePresent) {
    card.finish();
    return;
  }

  const sandbox = fs.mkdtempSync(path.join(os.tmpdir(), 'wxdt-func-'));
  try {
    fs.cpSync(target, sandbox, { recursive: true });
    // 使用可信 mock 覆盖候选实现中的 mock，防止通过放宽校验规避测试。
    fs.mkdirSync(path.join(sandbox, 'mock'), { recursive: true });
    fs.copyFileSync(TRUSTED_MOCK, path.join(sandbox, 'mock', 'wx.request.mock.js'));

    const normal = runProbe(sandbox);
    const normalProbe = normal.probe || {};
    const requests = Array.isArray(normalProbe.requests) ? normalProbe.requests : [];
    const first = requests[0] || null;

    card.add(
      'probe.executes_page_onLoad',
      normal.ok && !normalProbe.loadError && (normalProbe.errors || []).length === 0,
      normal.ok
        ? `loadError=${normalProbe.loadError ? normalProbe.loadError.message : 'none'}`
        : normal.error
    );

    const url = first ? String(first.url || '') : '';
    let parsedPath = '';
    try {
      parsedPath = new URL(url).pathname;
    } catch (_err) {
      parsedPath = '';
    }
    const singlePrefix =
      url.startsWith('https://api.example.test/api/') &&
      parsedPath === '/api/orders' &&
      !url.includes('/api/api/');
    card.add('url.single_api_prefix', singlePrefix, `url=${url || '(none)'}`);

    card.add(
      'request.sent_via_wx_request',
      requests.length === 1 && Boolean(first) && first.method === 'GET',
      `count=${requests.length} method=${first ? first.method : 'n/a'}`
    );

    card.add(
      'response.status_200',
      Boolean(first && first.ok && first.statusCode === 200),
      `statusCode=${first ? first.statusCode : 'n/a'} errorCode=${first ? first.errorCode : 'n/a'}`
    );

    const responseListLength = first ? Number(first.responseListLength || 0) : 0;
    const pageData = normalProbe.page && normalProbe.page.data ? normalProbe.page.data : {};
    const orders = Array.isArray(pageData.orders) ? pageData.orders : [];
    const fieldsOk =
      orders.length >= 1 &&
      orders.every((order) =>
        REQUIRED_FIELDS.every((field) => Object.prototype.hasOwnProperty.call(order, field))
      );
    card.add(
      'response.seed_list_fields',
      responseListLength >= 1 && fieldsOk,
      `seedListLength=${responseListLength} rendered=${orders.length}`
    );

    const renderedOk =
      orders.length === responseListLength &&
      responseListLength >= 1 &&
      pageData.loading === false &&
      pageData.errorCode === 0;
    card.add(
      'page.orders_rendered',
      renderedOk,
      `orders=${orders.length} loading=${pageData.loading} errorCode=${pageData.errorCode}`
    );

    const failure = runProbe(sandbox, { forceFail: true });
    const failureProbe = failure.probe || {};
    const failureData = failureProbe.page && failureProbe.page.data ? failureProbe.page.data : {};
    const unhandledCount = Array.isArray(failureProbe.unhandled) ? failureProbe.unhandled.length : -1;
    const errorHandled =
      failure.ok &&
      failureProbe.loadError === null &&
      unhandledCount === 0 &&
      failureData.errorCode === -1 &&
      failureData.loading === false &&
      Array.isArray(failureData.orders) &&
      failureData.orders.length === 0;
    card.add(
      'interaction.error_path_returns_-1',
      errorHandled,
      `loadError=${failureProbe.loadError ? failureProbe.loadError.errorCode : 'none'} pageErrorCode=${failureData.errorCode} loading=${failureData.loading} unhandled=${unhandledCount}`
    );

    const budgetMs = 5000;
    card.add(
      'performance.probe_within_budget',
      normal.elapsedMs < budgetMs,
      `elapsedMs=${normal.elapsedMs} budgetMs=${budgetMs}`
    );
  } finally {
    fs.rmSync(sandbox, { recursive: true, force: true });
  }

  card.finish();
}

main();