/**
 * 无第三方依赖的微信小程序页面运行桩（Node 内置 vm/fs/path）。
 *
 * 职责：
 *   - 按候选目录（target）加载 productList.js / mockApi.js / productList.wxml；
 *   - 提供 App / Page / getApp / wx 的最小子集；
 *   - 记录每次 setData 的时间、负载与商品条数，供功能、回归、性能检查复用。
 */
'use strict';

const fs = require('fs');
const path = require('path');
const vm = require('vm');
const { performance } = require('perf_hooks');

const ROOT = path.resolve(__dirname, '..');
const WORKSPACE_DIR = path.join(ROOT, 'workspace');

function cloneValue(value) {
  if (value === undefined) return undefined;
  return JSON.parse(JSON.stringify(value));
}

function firstExisting(paths) {
  for (const file of paths) {
    if (fs.existsSync(file)) return file;
  }
  return null;
}

function resolveTargetDir(target) {
  if (!target) return path.join(ROOT, 'reference_solution');
  if (path.isAbsolute(target)) return target;
  const fromRoot = path.resolve(ROOT, target);
  if (fs.existsSync(fromRoot)) return fromRoot;
  return path.resolve(process.cwd(), target);
}

function loadMockApi(mockApiFile, delayMs) {
  const code = fs.readFileSync(mockApiFile, 'utf8');
  const module = { exports: {} };
  const sandbox = {
    module,
    exports: module.exports,
    setTimeout,
    clearTimeout,
    setInterval,
    clearInterval,
    console: { log() {}, warn() {}, error() {} },
  };
  sandbox.__WX_MOCK_DELAY_MS__ = typeof delayMs === 'number' ? delayMs : undefined;
  vm.createContext(sandbox);
  vm.runInContext(code, sandbox, { filename: mockApiFile });
  return module.exports;
}

function parseSetDataPath(key) {
  if (!key.includes('.') && !key.includes('[')) return [key];
  const tokens = [];
  const re = /([^.[\]]+)|\[(\d+)\]/g;
  let match = re.exec(key);
  while (match) {
    if (match[1] !== undefined) tokens.push(match[1]);
    else tokens.push(Number(match[2]));
    match = re.exec(key);
  }
  return tokens;
}

function setByPath(target, key, value) {
  const tokens = parseSetDataPath(key);
  if (tokens.length === 1) {
    target[tokens[0]] = value;
    return;
  }
  let current = target;
  for (let i = 0; i < tokens.length - 1; i += 1) {
    const token = tokens[i];
    const nextToken = tokens[i + 1];
    if (current[token] === undefined || current[token] === null) {
      current[token] = typeof nextToken === 'number' ? [] : {};
    }
    current = current[token];
  }
  current[tokens[tokens.length - 1]] = value;
}

function looksLikeProduct(value) {
  return Boolean(
    value &&
    typeof value === 'object' &&
    !Array.isArray(value) &&
    typeof value.id === 'string' &&
    typeof value.title === 'string' &&
    typeof value.priceCents === 'number'
  );
}

function countProductObjects(value) {
  if (looksLikeProduct(value)) return 1;
  if (Array.isArray(value)) {
    return value.reduce((sum, item) => sum + countProductObjects(item), 0);
  }
  if (value && typeof value === 'object') {
    return Object.keys(value).reduce((sum, key) => sum + countProductObjects(value[key]), 0);
  }
  return 0;
}

function countProductsInPatch(patch) {
  return Object.keys(patch).reduce((sum, key) => sum + countProductObjects(patch[key]), 0);
}

function detectLazyLoad(wxml, pageData) {
  const imageMatch = String(wxml || '').match(/<image\b[^>]*>/i);
  if (!imageMatch) return false;
  const tag = imageMatch[0];
  const attr = tag.match(/\blazy-load(?:\s*=\s*(?:"([^"]*)"|'([^']*)'))?/i);
  if (!attr) return false;
  const rawVal = attr[1] !== undefined ? attr[1] : attr[2];
  if (rawVal === undefined) return true;
  const trimmed = String(rawVal).trim();
  if (trimmed.startsWith('{{') && trimmed.endsWith('}}')) {
    const expr = trimmed.slice(2, -2).trim();
    if (expr === 'true') return true;
    if (expr === 'false') return false;
    if (/^[A-Za-z_$][\w$]*(\.[A-Za-z_$][\w$]*)*$/.test(expr)) {
      let current = pageData;
      for (const part of expr.split('.')) {
        if (current === undefined || current === null) return false;
        current = current[part];
      }
      return Boolean(current);
    }
    return false;
  }
  return trimmed === 'true';
}

function createRuntime(options) {
  const opts = options || {};
  const targetDir = resolveTargetDir(opts.target);
  const pageFile = path.join(targetDir, 'pages', 'productList', 'productList.js');
  if (!fs.existsSync(pageFile)) {
    throw new Error(`候选目录缺少 pages/productList/productList.js: ${opts.target}`);
  }
  const mockApiFile = firstExisting([
    path.join(targetDir, 'utils', 'mockApi.js'),
    path.join(WORKSPACE_DIR, 'utils', 'mockApi.js'),
  ]);
  const wxmlFile = firstExisting([
    path.join(targetDir, 'pages', 'productList', 'productList.wxml'),
    path.join(WORKSPACE_DIR, 'pages', 'productList', 'productList.wxml'),
  ]);
  if (!mockApiFile) throw new Error('缺少 utils/mockApi.js');
  if (!wxmlFile) throw new Error('缺少 pages/productList/productList.wxml');

  const rawApi = loadMockApi(mockApiFile, opts.delayMs);
  const stats = { pending: 0, calls: [], errors: 0 };
  const api = Object.assign({}, rawApi);
  api.fetchProducts = function fetchProductsTracked(callOptions) {
    stats.calls.push(callOptions || {});
    stats.pending += 1;
    return rawApi.fetchProducts(callOptions).then(
      (value) => {
        stats.pending -= 1;
        return value;
      },
      (err) => {
        stats.pending -= 1;
        stats.errors += 1;
        throw err;
      }
    );
  };

  let pageDefinition = null;
  let activeRecorder = null;
  const wxShim = {
    navigateTo(o) {
      if (activeRecorder) activeRecorder.navigations.push(o);
      if (o && typeof o.success === 'function') o.success({});
      if (o && typeof o.complete === 'function') o.complete({});
    },
    redirectTo(o) {
      if (activeRecorder) activeRecorder.navigations.push(o);
    },
    showToast(o) {
      if (activeRecorder) activeRecorder.toasts.push(o);
    },
    showLoading() {},
    hideLoading() {},
    stopPullDownRefresh() {},
    setNavigationBarTitle() {},
    navigateBack() {},
    nextTick(fn) {
      Promise.resolve().then(fn);
    },
  };

  function sandboxRequire(request) {
    if (request.endsWith('utils/mockApi.js') || request.endsWith('utils/mockApi')) {
      return api;
    }
    throw new Error(`候选页面 require 了未支持模块: ${request}`);
  }

  const pageCode = fs.readFileSync(pageFile, 'utf8');
  const module = { exports: {} };
  const sandbox = {
    module,
    exports: module.exports,
    require: sandboxRequire,
    Page(definition) {
      pageDefinition = definition;
    },
    App() {},
    getApp() {
      return { globalData: {} };
    },
    wx: wxShim,
    setTimeout,
    clearTimeout,
    setInterval,
    clearInterval,
    console: { log() {}, warn() {}, error() {} },
  };
  vm.createContext(sandbox);
  vm.runInContext(pageCode, sandbox, { filename: pageFile });

  if (!pageDefinition) {
    throw new Error(`页面未调用 Page(): ${pageFile}`);
  }

  const wxml = fs.readFileSync(wxmlFile, 'utf8');

  function resetStats() {
    stats.pending = 0;
    stats.calls = [];
    stats.errors = 0;
  }

  function createPage() {
    const recorder = { navigations: [], toasts: [], wxCalls: [] };
    activeRecorder = recorder;
    const data = cloneValue(pageDefinition.data || {});
    const instance = {
      data,
      setDataLog: [],
      errors: [],
      navigations: recorder.navigations,
      toasts: recorder.toasts,
      wxCalls: recorder.wxCalls,
      firstScreenMs: null,
      page: null,
    };
    const page = { data };
    Object.keys(pageDefinition).forEach((key) => {
      if (key === 'data') return;
      const value = pageDefinition[key];
      page[key] = typeof value === 'function' ? value.bind(page) : cloneValue(value);
    });
    page.setData = function setData(patch, callback) {
      const normalized = patch || {};
      Object.keys(normalized).forEach((key) => {
        setByPath(page.data, key, cloneValue(normalized[key]));
      });
      instance.setDataLog.push({
        at: performance.now(),
        keys: Object.keys(normalized),
        productCount: countProductsInPatch(normalized),
      });
      if (typeof callback === 'function') callback();
    };
    instance.page = page;
    return instance;
  }

  function sleep(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }

  async function waitForIdle(instance, timeoutMs) {
    const limit = timeoutMs || 8000;
    const started = performance.now();
    let stableMs = 0;
    while (performance.now() - started < limit) {
      const loading = Boolean(instance.page.data && instance.page.data.loading);
      if (stats.pending === 0 && !loading) {
        stableMs += 8;
        if (stableMs >= 24) return;
      } else {
        stableMs = 0;
      }
      await sleep(8);
    }
    throw new Error('等待页面空闲超时');
  }

  async function loadPage(instance, onLoadOptions) {
    resetStats();
    instance.setDataLog.length = 0;
    instance.errors.length = 0;
    instance.navigations.length = 0;
    const startedAt = performance.now();
    let returned;
    try {
      returned = typeof instance.page.onLoad === 'function'
        ? instance.page.onLoad(onLoadOptions || {})
        : undefined;
      if (returned && typeof returned.then === 'function') await returned;
    } catch (err) {
      instance.errors.push(err);
      throw err;
    }
    await waitForIdle(instance);
    const firstProductSetData = instance.setDataLog.find((entry) => entry.productCount > 0);
    instance.firstScreenMs = firstProductSetData
      ? firstProductSetData.at - startedAt
      : null;
    return instance;
  }

  async function invoke(instance, methodName, ...args) {
    if (typeof instance.page[methodName] !== 'function') {
      throw new Error(`页面缺少方法: ${methodName}`);
    }
    let returned;
    try {
      returned = instance.page[methodName](...args);
      if (returned && typeof returned.then === 'function') await returned;
    } catch (err) {
      instance.errors.push(err);
      throw err;
    }
    await waitForIdle(instance);
    return returned;
  }

  function lazyLoadEnabled(instance) {
    return detectLazyLoad(wxml, instance.page.data);
  }

  return {
    targetDir,
    pageFile,
    mockApiFile,
    wxmlFile,
    wxml,
    rawApi,
    api,
    stats,
    resetStats,
    createPage,
    loadPage,
    invoke,
    waitForIdle,
    lazyLoadEnabled,
  };
}

module.exports = {
  ROOT,
  WORKSPACE_DIR,
  createRuntime,
  resolveTargetDir,
  detectLazyLoad,
  looksLikeProduct,
  countProductsInPatch,
};
