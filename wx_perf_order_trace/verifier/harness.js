#!/usr/bin/env node
// Deterministic Node.js runtime harness for the mini program verifier.
// It emulates the small subset of the WeChat mini program Page runtime that
// the order list exercise relies on: Page(), setData(), wx.navigateTo(),
// lifecycle methods and WXML wx:for / bindtap / bindscrolltolower discovery.
'use strict';

const fs = require('fs');
const path = require('path');

function parseArgs(argv) {
  const args = {};
  for (let i = 2; i < argv.length; i++) {
    const token = argv[i];
    if (token.startsWith('--')) {
      const key = token.slice(2);
      const value = argv[i + 1] && !argv[i + 1].startsWith('--') ? argv[++i] : 'true';
      args[key] = value;
    }
  }
  return args;
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function setByPath(root, key, value) {
  const parts = key.replace(/\[(\d+)\]/g, '.$1').split('.');
  let cursor = root;
  for (let i = 0; i < parts.length - 1; i++) {
    const part = parts[i];
    if (cursor[part] === undefined || cursor[part] === null) {
      cursor[part] = /^\d+$/.test(parts[i + 1]) ? [] : {};
    }
    cursor = cursor[part];
  }
  cursor[parts[parts.length - 1]] = value;
}

function resolvePath(root, expr) {
  const parts = expr.trim().split('.');
  let cursor = root;
  for (const part of parts) {
    if (cursor === null || cursor === undefined) {
      return undefined;
    }
    cursor = cursor[part];
  }
  return cursor;
}

function parseWxml(wxmlPath) {
  if (!fs.existsSync(wxmlPath)) {
    return { forExpr: null, tapHandler: null, scrollHandler: null };
  }
  const text = fs.readFileSync(wxmlPath, 'utf8');
  let forExpr = null;
  const forMatch = text.match(/wx:for\s*=\s*"\{\{\s*([^}]+?)\s*\}\}"/);
  if (forMatch) {
    let expr = forMatch[1].trim();
    const inMatch = expr.match(/\s+in\s+(.+)$/);
    if (inMatch) {
      expr = inMatch[1].trim();
    }
    forExpr = expr;
  }
  const tapMatch = text.match(/bind(?::)?tap\s*=\s*"([^"]+)"/);
  const scrollMatch = text.match(/bind(?::)?scrolltolower\s*=\s*"([^"]+)"/);
  return {
    forExpr,
    tapHandler: tapMatch ? tapMatch[1].trim() : null,
    scrollHandler: scrollMatch ? scrollMatch[1].trim() : null,
  };
}

function clearWorkspaceRequireCache(workspace) {
  const root = path.resolve(workspace) + path.sep;
  for (const key of Object.keys(require.cache)) {
    if (key.startsWith(root)) {
      delete require.cache[key];
    }
  }
}

function createPageInstance(definition, counters) {
  const instance = {};
  for (const key of Object.keys(definition)) {
    if (typeof definition[key] === 'function') {
      instance[key] = definition[key].bind(instance);
    } else {
      instance[key] = definition[key];
    }
  }
  instance.data = JSON.parse(JSON.stringify(definition.data || {}));
  instance.setData = function setData(patch, callback) {
    counters.setDataCalls += 1;
    const payload = patch || {};
    let bytes = 0;
    try {
      bytes = JSON.stringify(payload).length;
    } catch (err) {
      bytes = 0;
    }
    if (bytes > counters.maxSetDataBytes) {
      counters.maxSetDataBytes = bytes;
    }
    for (const key of Object.keys(payload)) {
      if (key.includes('.') || key.includes('[')) {
        setByPath(instance.data, key, payload[key]);
      } else {
        instance.data[key] = payload[key];
      }
    }
    if (typeof callback === 'function') {
      callback();
    }
  };
  return instance;
}

async function waitForSettle(api, result, timeoutMs) {
  if (result && typeof result.then === 'function') {
    await result;
  }
  const deadline = Date.now() + timeoutMs;
  let quietRounds = 0;
  while (Date.now() < deadline) {
    await sleep(5);
    const stats = api.getStats();
    if (stats.active === 0) {
      quietRounds += 1;
      if (quietRounds >= 2) {
        break;
      }
    } else {
      quietRounds = 0;
    }
  }
}

async function loadPageModule(workspace, pageRelPath) {
  const jsPath = path.join(workspace, pageRelPath + '.js');
  let captured = null;
  global.Page = function Page(definition) {
    captured = definition;
  };
  delete require.cache[require.resolve(jsPath)];
  require(jsPath);
  if (!captured) {
    throw new Error('Page() was not called by ' + pageRelPath + '.js');
  }
  return captured;
}

async function main() {
  const args = parseArgs(process.argv);
  const workspace = path.resolve(args.workspace);
  const config = args.config ? JSON.parse(args.config) : {};
  const latencyMs = Number(config.latencyMs !== undefined ? config.latencyMs : 1);
  const transientErrorEvery = Number(
    config.transientErrorEvery !== undefined ? config.transientErrorEvery : 7
  );
  const scrollLimit = Number(config.scrollLimit || 120);

  const errors = [];
  const navCalls = [];
  global.wx = {
    navigateTo(options) {
      navCalls.push(options || {});
      const cb = options && options.success;
      if (typeof cb === 'function') cb({});
    },
    showToast() {},
    setNavigationBarTitle() {},
  };
  global.App = function App() {};
  global.getApp = function getApp() {
    return {};
  };

  const appJsonPath = path.join(workspace, 'app.json');
  const appJson = fs.existsSync(appJsonPath)
    ? JSON.parse(fs.readFileSync(appJsonPath, 'utf8'))
    : {};
  const appPages = Array.isArray(appJson.pages) ? appJson.pages : [];

  const indexWxml = parseWxml(path.join(workspace, 'pages/index/index.wxml'));
  const indexCounters = { setDataCalls: 0, maxSetDataBytes: 0 };
  let indexPage = null;
  let stats = null;
  let initialRenderedCount = null;
  let setDataCallsOnLoad = 0;
  let maxSetDataBytesOnLoad = 0;
  let scrollCounts = [];
  let finalOrders = [];
  let clickUrl = null;
  let listData = null;
  let api = null;
  let loadError = null;

  try {
    clearWorkspaceRequireCache(workspace);
    api = require(path.join(workspace, 'utils/api.js'));
    api.reset({ latencyMs, transientErrorEvery, transientFailures: config.transientFailures });

    const definition = await loadPageModule(workspace, 'pages/index/index');
    indexPage = createPageInstance(definition, indexCounters);
    const startResult = indexPage.onLoad ? indexPage.onLoad({}) : undefined;
    try {
      await waitForSettle(api, startResult, 8000);
    } catch (err) {
      loadError = String(err && err.message ? err.message : err);
    }
    if (typeof indexPage.onShow === 'function') {
      await indexPage.onShow();
    }
    if (typeof indexPage.onReady === 'function') {
      await indexPage.onReady();
    }
    await waitForSettle(api, undefined, 2000);

    stats = api.getStats();

    const resolveRendered = () => {
      if (!indexWxml.forExpr) return [];
      const value = resolvePath(indexPage.data, indexWxml.forExpr);
      return Array.isArray(value) ? value : [];
    };

    const initialList = resolveRendered();
    initialRenderedCount = initialList.length;
    setDataCallsOnLoad = indexCounters.setDataCalls;
    maxSetDataBytesOnLoad = indexCounters.maxSetDataBytes;
    scrollCounts = [initialRenderedCount];

    if (indexWxml.tapHandler && typeof indexPage[indexWxml.tapHandler] === 'function' && initialList.length > 0) {
      const first = initialList[0];
      const orderId = first && (first.order_id || first.orderId || first.id);
      if (orderId) {
        indexPage[indexWxml.tapHandler]({
          currentTarget: { dataset: { id: orderId } },
          detail: {},
        });
        if (navCalls.length > 0) {
          clickUrl = navCalls[navCalls.length - 1].url || null;
        }
      }
    }

    if (indexWxml.scrollHandler && typeof indexPage[indexWxml.scrollHandler] === 'function') {
      let stagnant = 0;
      for (let i = 0; i < scrollLimit; i++) {
        const before = resolveRendered().length;
        const result = indexPage[indexWxml.scrollHandler]({ detail: {} });
        if (result && typeof result.then === 'function') {
          await result;
        }
        const after = resolveRendered().length;
        scrollCounts.push(after);
        if (after === before) {
          stagnant += 1;
          if (stagnant >= 2) break;
        } else {
          stagnant = 0;
        }
        if (after >= 500) break;
      }
    }

    finalOrders = resolveRendered().map((item) => ({
      order_id: item.order_id,
      sku_id: item.sku_id,
      price_cents: item.price_cents,
      created_at: item.created_at,
      priceText: item.priceText,
    }));

    // Load the detail page for click-regression functional checks.
    if (finalOrders.length > 0) {
      const sampleId = finalOrders[0].order_id;
      api.reset({ latencyMs, transientErrorEvery: 0 });
      const listDef = await loadPageModule(workspace, 'pages/list/list');
      const listCounters = { setDataCalls: 0, maxSetDataBytes: 0 };
      const listPage = createPageInstance(listDef, listCounters);
      const listResult = listPage.onLoad ? listPage.onLoad({ order_id: sampleId }) : undefined;
      await waitForSettle(api, listResult, 3000);
      listData = {
        data: listPage.data,
        sampleId,
      };
    }
  } catch (err) {
    errors.push(String(err && err.stack ? err.stack : err));
  }

  process.stdout.write(
    JSON.stringify({
      ok: errors.length === 0,
      errors,
      loadError,
      appPages,
      wxml: indexWxml,
      setDataCallsOnLoad,
      maxSetDataBytesOnLoad,
      initialRenderedCount,
      scrollCounts,
      orders: finalOrders,
      stats: stats || {
        attempts: 0,
        resolved: 0,
        rejected: 0,
        active: 0,
        maxConcurrent: 0,
        wallMs: 0,
        resolvedIds: [],
      },
      navCalls,
      clickUrl,
      listData,
    })
  );
}

main().catch((err) => {
  process.stdout.write(
    JSON.stringify({ ok: false, errors: [String(err && err.stack ? err.stack : err)] })
  );
});
