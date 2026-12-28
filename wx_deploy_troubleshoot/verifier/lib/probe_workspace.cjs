#!/usr/bin/env node
'use strict';

const fs = require('fs');
const path = require('path');

const args = process.argv.slice(2);
const workspaceDir = path.resolve(args[0] || '.');
const forceFail = args.includes('--force-fail');

const unhandled = [];

function serializeError(err) {
  if (err === null || err === undefined) {
    return { message: String(err), errorCode: null, statusCode: null };
  }
  if (typeof err === 'string') {
    return { message: err, errorCode: null, statusCode: null };
  }
  const rawCode = typeof err.errorCode === 'number'
    ? err.errorCode
    : (typeof err.errno === 'number' ? err.errno : null);
  return {
    message: err.message || err.errMsg || String(err),
    errorCode: rawCode,
    statusCode: typeof err.statusCode === 'number' ? err.statusCode : null,
  };
}

process.on('unhandledRejection', (reason) => {
  unhandled.push(serializeError(reason));
});

function clearRequireCacheFor(dir) {
  const prefix = path.resolve(dir) + path.sep;
  for (const key of Object.keys(require.cache)) {
    if (key.startsWith(prefix)) {
      delete require.cache[key];
    }
  }
}

async function main() {
  const result = {
    requests: [],
    page: null,
    loadError: null,
    unhandled: [],
    errors: [],
  };

  try {
    const mockPath = path.join(workspaceDir, 'mock', 'wx.request.mock.js');
    if (!fs.existsSync(mockPath)) {
      throw new Error('missing mock/wx.request.mock.js');
    }
    clearRequireCacheFor(workspaceDir);
    const mockModule = require(mockPath);
    if (typeof mockModule.installMock !== 'function') {
      throw new Error('mock/wx.request.mock.js must export installMock()');
    }
    const mock = mockModule.installMock({ forceFail });

    let pageDef = null;
    globalThis.Page = (def) => {
      pageDef = def;
    };
    globalThis.App = () => {};

    const pagePath = path.join(workspaceDir, 'pages', 'order', 'order.js');
    if (!fs.existsSync(pagePath)) {
      throw new Error('missing pages/order/order.js');
    }
    require(pagePath);
    if (!pageDef) {
      throw new Error('pages/order/order.js did not call Page()');
    }

    const page = Object.create(pageDef);
    page.data = pageDef.data ? JSON.parse(JSON.stringify(pageDef.data)) : {};
    page.setData = function setData(patch) {
      this.data = Object.assign({}, this.data, patch);
    };

    if (typeof page.onLoad !== 'function') {
      throw new Error('page definition has no onLoad()');
    }

    try {
      const ret = page.onLoad();
      if (ret && typeof ret.then === 'function') {
        await ret;
      }
    } catch (err) {
      result.loadError = serializeError(err);
    }

    await new Promise((resolve) => setTimeout(resolve, 0));

    result.requests = (mock.calls || []).map((call) => ({ ...call }));
    result.page = { data: JSON.parse(JSON.stringify(page.data)) };
  } catch (err) {
    result.errors.push(serializeError(err).message);
  }

  result.unhandled = unhandled;
  process.stdout.write(`${JSON.stringify(result)}\n`);
}

main();