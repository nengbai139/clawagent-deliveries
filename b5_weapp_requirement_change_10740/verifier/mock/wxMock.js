#!/usr/bin/env node
'use strict';

/*
 * 同构微信小程序运行时替身（miniprogram-simulate 未就绪时的可执行替代）：
 * - 提供 Page / App / getApp 全局与 setData；
 * - 覆盖 wx.navigateTo、wx.setStorageSync / getStorageSync、wx.request 等 API；
 * - 内置 mock 服务端（GET /api/members/:id、PUT /api/members/:id/tier）；
 * - 用最小 WXML 渲染器把 page.data 渲染成文本，供交互层断言。
 * 每个场景在独立进程运行，固定 Date.now() 以保证结果可复现。
 */

const fs = require('fs');
const path = require('path');

function parseArgs(argv) {
  const args = { workspace: null, scenario: null, now: 1767000000000 };
  for (let i = 2; i < argv.length; i += 1) {
    const key = argv[i];
    if (key === '--workspace') {
      args.workspace = argv[++i];
    } else if (key === '--scenario') {
      args.scenario = argv[++i];
    } else if (key === '--now') {
      args.now = Number(argv[++i]);
    } else if (key === '--list') {
      args.list = true;
    }
  }
  return args;
}

function clone(value) {
  if (value === undefined) {
    return undefined;
  }
  return JSON.parse(JSON.stringify(value));
}

function parseAttrs(raw) {
  const attrs = {};
  if (!raw) {
    return attrs;
  }
  const re = /([^\s=]+)(?:\s*=\s*"([^"]*)")?/g;
  let match;
  while ((match = re.exec(raw)) !== null) {
    attrs[match[1]] = match[2] === undefined ? '' : match[2];
  }
  return attrs;
}

function parseWxml(source) {
  const root = { type: 'root', children: [] };
  const stack = [root];
  const re = /<!--[\s\S]*?-->|<\/([A-Za-z0-9_-]+)\s*>|<([A-Za-z0-9_-]+)((?:\s+[^<>]*?)?)\s*(\/?)>|([^<]+)/g;
  let match;
  while ((match = re.exec(source)) !== null) {
    if (match[1]) {
      const tag = match[1];
      while (stack.length > 1) {
        const node = stack.pop();
        if (node.tag === tag) {
          break;
        }
      }
    } else if (match[2]) {
      const node = {
        type: 'element',
        tag: match[2],
        attrs: parseAttrs(match[3] || ''),
        children: []
      };
      stack[stack.length - 1].children.push(node);
      if (!match[4]) {
        stack.push(node);
      }
    } else if (match[5] !== undefined) {
      if (match[5].trim().length > 0) {
        stack[stack.length - 1].children.push({ type: 'text', text: match[5] });
      }
    }
  }
  return root;
}

function evalExpr(expr, scope) {
  try {
    const keys = Object.keys(scope);
    const values = keys.map((key) => scope[key]);
    // eslint-disable-next-line no-new-func
    const fn = new Function(...keys, 'return (' + expr + ');');
    return fn(...values);
  } catch (err) {
    return undefined;
  }
}

function interpolate(text, scope) {
  return text.replace(/\{\{([\s\S]*?)\}\}/g, (_, expr) => {
    const value = evalExpr(expr.trim(), scope);
    if (value === undefined || value === null) {
      return '';
    }
    return String(value);
  });
}

function evalCondition(value, scope) {
  const match = /^\s*\{\{([\s\S]*)\}\}\s*$/.exec(String(value || ''));
  if (match) {
    return evalExpr(match[1].trim(), scope);
  }
  return value === true || value === 'true';
}

function renderNodes(nodes, scope, out) {
  let chainMatched = null;
  for (const node of nodes) {
    if (node.type === 'text') {
      out.push(interpolate(node.text, scope));
      chainMatched = null;
      continue;
    }
    const attrs = node.attrs || {};
    if (Object.prototype.hasOwnProperty.call(attrs, 'wx:if')) {
      const condition = Boolean(evalCondition(attrs['wx:if'], scope));
      chainMatched = condition;
      if (condition) {
        renderElement(node, scope, out);
      }
      continue;
    }
    if (Object.prototype.hasOwnProperty.call(attrs, 'wx:elif')) {
      if (chainMatched === null) {
        chainMatched = false;
      }
      if (!chainMatched) {
        const condition = Boolean(evalCondition(attrs['wx:elif'], scope));
        if (condition) {
          chainMatched = true;
          renderElement(node, scope, out);
        }
      }
      continue;
    }
    if (Object.prototype.hasOwnProperty.call(attrs, 'wx:else')) {
      if (chainMatched === false) {
        renderElement(node, scope, out);
      }
      chainMatched = null;
      continue;
    }
    chainMatched = null;
    renderElement(node, scope, out);
  }
}

function renderElement(node, scope, out) {
  const attrs = node.attrs || {};
  if (Object.prototype.hasOwnProperty.call(attrs, 'wx:for')) {
    const list = evalCondition(attrs['wx:for'], scope);
    const items = Array.isArray(list) ? list : [];
    const itemNameRaw = attrs['wx:for-item'] || '';
    const itemName = itemNameRaw ? itemNameRaw.replace(/[{}]/g, '').trim() : 'item';
    for (let index = 0; index < items.length; index += 1) {
      const childScope = Object.assign({}, scope, { [itemName]: items[index], index });
      out.push('<' + node.tag + '>');
      renderNodes(node.children || [], childScope, out);
      out.push('</' + node.tag + '>');
    }
    return;
  }
  out.push('<' + node.tag + '>');
  renderNodes(node.children || [], scope, out);
  out.push('</' + node.tag + '>');
}

function renderWxml(wxmlSource, scope) {
  const tree = parseWxml(wxmlSource);
  const out = [];
  renderNodes(tree.children, scope, out);
  return out.join('');
}

function makeV2Cache(now, data, expiredDelta, extra) {
  return Object.assign({
    version: 2,
    cached_at: now - 1000,
    expired_at: now + (expiredDelta === undefined ? 60000 : expiredDelta),
    data
  }, extra || {});
}

function buildScenarios(now) {
  const farFuture = 4102444800000;
  const cachedSilver = {
    member_id: 'M1001',
    name: '缓存会员（虚构）',
    tier: 'silver',
    tier_label: '银卡会员',
    privileges: ['积分兑换', '生日礼遇'],
    expired_at: farFuture,
    renewal_count: 5
  };
  return {
    load_network: {
      memberId: 'M1001'
    },
    load_member_missing_renewal_count: {
      memberId: 'M1003'
    },
    load_cache_hit_v2: {
      memberId: 'M1001',
      storage: {
        member_detail_cache: makeV2Cache(now, cachedSilver)
      }
    },
    load_legacy_v1: {
      memberId: 'M1001',
      storage: {
        member_detail_cache: {
          version: 1,
          cached_at: now - 1000,
          expired_at: now + 60000,
          member: {
            member_id: 'M1001',
            name: '旧缓存会员（虚构）',
            tier: 'gold',
            expired_at: farFuture
          }
        }
      }
    },
    load_legacy_v1_platinum: {
      memberId: 'M1001',
      storage: {
        member_detail_cache: {
          version: 1,
          cached_at: now - 1000,
          expired_at: now + 60000,
          member: {
            member_id: 'M1001',
            name: '铂金旧缓存（虚构）',
            tier: 'platinum',
            expired_at: farFuture
          }
        }
      }
    },
    load_legacy_v1_missing_fields: {
      memberId: 'M1003',
      storage: {
        member_detail_cache: {
          version: 1,
          cached_at: now - 1000,
          expired_at: now + 60000,
          member: {
            member_id: 'M1003',
            name: '缺字段旧缓存（虚构）',
            tier: 'silver',
            expired_at: farFuture
          }
        }
      }
    },
    cache_expiry_equal: {
      memberId: 'M1001',
      storage: {
        member_detail_cache: makeV2Cache(now, Object.assign({}, cachedSilver, {
          name: '边界缓存（虚构）'
        }), 0)
      }
    },
    cache_expiry_passed: {
      memberId: 'M1001',
      storage: {
        member_detail_cache: makeV2Cache(now, Object.assign({}, cachedSilver, {
          name: '过期缓存（虚构）'
        }), -1)
      }
    },
    cache_missing_expired_at: {
      memberId: 'M1001',
      storage: {
        member_detail_cache: {
          version: 2,
          cached_at: now - 1000,
          data: Object.assign({}, cachedSilver, { name: '缺过期字段缓存（虚构）' })
        }
      }
    },
    load_network_error: {
      memberId: 'M1001',
      failures: { 'GET /api/members/M1001': 'network' }
    },
    load_not_found: {
      memberId: 'M9999'
    },
    upgrade_success: {
      memberId: 'M1001',
      action: 'tap_upgrade',
      tapTier: 'platinum'
    },
    upgrade_from_legacy_cache: {
      memberId: 'M1002',
      storage: {
        member_detail_cache: {
          version: 1,
          cached_at: now - 1000,
          expired_at: now + 60000,
          member: {
            member_id: 'M1002',
            name: '旧缓存周远（虚构）',
            tier: 'basic',
            expired_at: farFuture
          }
        }
      },
      action: 'handle_upgrade',
      tapTier: 'silver'
    },
    upgrade_failure_network: {
      memberId: 'M1001',
      failures: { 'PUT /api/members/M1001/tier': 'network' },
      action: 'handle_upgrade',
      tapTier: 'platinum'
    },
    upgrade_failure_http: {
      memberId: 'M1001',
      failures: { 'PUT /api/members/M1001/tier': 'http500' },
      action: 'handle_upgrade',
      tapTier: 'platinum'
    },
    upgrade_invalid_tier: {
      memberId: 'M1001',
      action: 'handle_upgrade',
      tapTier: 'diamond'
    },
    privilege_nav: {
      memberId: 'M1001',
      action: 'tap_privilege'
    },
    regression_cache_miss_then_hit: {
      memberId: 'M1001',
      action: 'reload_page'
    }
  };
}

async function runScenario(workspace, scenarioName, options) {
  const now = typeof options.now === 'number' ? options.now : 1767000000000;
  const scenarios = buildScenarios(now);
  const scenario = scenarios[scenarioName];
  if (!scenario) {
    throw new Error('unknown scenario: ' + scenarioName);
  }

  const realNow = Date.now;
  Date.now = () => now;

  const workspaceDir = path.resolve(workspace);
  const seedPath = path.join(workspaceDir, 'data', 'seed.js');
  delete require.cache[require.resolve(seedPath)];
  const seed = require(seedPath);
  const serverMembers = clone(seed.MEMBERS || {});
  const tierMeta = clone(seed.TIERS || {});

  const storageMap = new Map();
  if (scenario.storage) {
    Object.keys(scenario.storage).forEach((key) => {
      storageMap.set(key, clone(scenario.storage[key]));
    });
  }

  const requests = [];
  const navigations = [];
  const toasts = [];
  const failures = scenario.failures || {};

  function projectMember(memberId) {
    const source = serverMembers[memberId];
    if (!source) {
      return null;
    }
    const meta = tierMeta[source.tier] || { tier_label: '', privileges: [] };
    const view = {
      member_id: source.member_id,
      name: source.name,
      tier: source.tier,
      tier_label: meta.tier_label,
      privileges: clone(meta.privileges || []),
      expired_at: source.expired_at
    };
    if (Object.prototype.hasOwnProperty.call(source, 'renewal_count')) {
      view.renewal_count = source.renewal_count;
    }
    return view;
  }

  function handleBackend(method, url, data) {
    const getMatch = /^\/api\/members\/([^/?]+)$/.exec(url);
    if (getMatch && method === 'GET') {
      const memberId = decodeURIComponent(getMatch[1]);
      const view = projectMember(memberId);
      if (!view) {
        return { statusCode: 404, data: { code: 'MEMBER_NOT_FOUND', message: '会员不存在' } };
      }
      return { statusCode: 200, data: { code: 'OK', data: view } };
    }
    const upgradeMatch = /^\/api\/members\/([^/?]+)\/tier$/.exec(url);
    if (upgradeMatch && method === 'PUT') {
      const memberId = decodeURIComponent(upgradeMatch[1]);
      const targetTier = data && data.tier;
      if (!Object.prototype.hasOwnProperty.call(tierMeta, targetTier)) {
        return { statusCode: 400, data: { code: 'INVALID_TIER', message: '不支持的会员等级' } };
      }
      const source = serverMembers[memberId];
      if (!source) {
        return { statusCode: 404, data: { code: 'MEMBER_NOT_FOUND', message: '会员不存在' } };
      }
      const currentCount = typeof source.renewal_count === 'number' ? source.renewal_count : 0;
      source.tier = targetTier;
      source.renewal_count = currentCount + 1;
      return { statusCode: 200, data: { code: 'OK', data: projectMember(memberId) } };
    }
    return { statusCode: 404, data: { code: 'NOT_FOUND', message: '接口不存在' } };
  }

  const wx = {
    setStorageSync(key, value) {
      storageMap.set(key, clone(value));
    },
    getStorageSync(key) {
      return storageMap.has(key) ? clone(storageMap.get(key)) : '';
    },
    removeStorageSync(key) {
      storageMap.delete(key);
    },
    clearStorageSync() {
      storageMap.clear();
    },
    getStorageInfoSync() {
      return { keys: Array.from(storageMap.keys()), currentSize: storageMap.size, limitSize: 10240 };
    },
    request(opts) {
      const method = String((opts && opts.method) || 'GET').toUpperCase();
      const url = opts && opts.url;
      const data = opts ? clone(opts.data) : undefined;
      requests.push({ method, url, data: data === undefined ? null : data });
      const failure = failures[method + ' ' + url];
      setTimeout(() => {
        if (failure === 'network') {
          if (opts && typeof opts.fail === 'function') {
            opts.fail({ errMsg: 'request:fail mock network error' });
          }
          return;
        }
        if (failure === 'http500') {
          if (opts && typeof opts.success === 'function') {
            opts.success({ statusCode: 500, data: { code: 'UPSTREAM_ERROR', message: '服务暂时不可用' } });
          }
          return;
        }
        const res = handleBackend(method, url, data);
        if (opts && typeof opts.success === 'function') {
          opts.success(res);
        }
      }, 0);
    },
    navigateTo(opts) {
      const url = opts && opts.url;
      const query = {};
      const idx = typeof url === 'string' ? url.indexOf('?') : -1;
      if (idx >= 0) {
        url.slice(idx + 1).split('&').forEach((pair) => {
          if (!pair) {
            return;
          }
          const parts = pair.split('=');
          query[decodeURIComponent(parts[0])] = decodeURIComponent(parts.slice(1).join('=') || '');
        });
      }
      navigations.push({ url, query });
      if (opts && typeof opts.success === 'function') {
        opts.success({ errMsg: 'navigateTo:ok' });
      }
    },
    showToast(opts) {
      toasts.push(clone(opts || {}));
    },
    setNavigationBarTitle() {},
    showLoading() {},
    hideLoading() {}
  };

  let pageConfig = null;
  let appConfig = null;
  const globals = {
    wx,
    Page(config) {
      pageConfig = config;
    },
    App(config) {
      appConfig = config;
    },
    getApp() {
      return appInstance;
    },
    getCurrentPages() {
      return pageInstance ? [pageInstance] : [];
    }
  };
  const appInstance = Object.assign({}, appConfig || {});
  Object.keys(globals).forEach((key) => {
    global[key] = globals[key];
  });

  function loadModule(filePath) {
    const resolved = require.resolve(filePath);
    delete require.cache[resolved];
    return require(resolved);
  }

  const appJs = path.join(workspaceDir, 'app.js');
  if (fs.existsSync(appJs)) {
    loadModule(appJs);
  }
  let pageInstance = null;
  if (appConfig) {
    pageInstance = Object.assign({}, appConfig);
  }
  const pageJs = path.join(workspaceDir, 'pages', 'member', 'member.js');
  let pageModuleError = null;
  try {
    loadModule(pageJs);
  } catch (err) {
    pageModuleError = err && (err.stack || err.message || String(err));
  }
  if (pageModuleError) {
    Date.now = realNow;
    return {
      ok: false,
      scenario: scenarioName,
      now,
      error: pageModuleError,
      requests,
      navigations,
      toasts,
      storage: Object.fromEntries(storageMap.entries())
    };
  }
  if (!pageConfig) {
    Date.now = realNow;
    throw new Error('page did not call Page(): ' + pageJs);
  }

  pageInstance = Object.assign({}, pageConfig);
  pageInstance.data = clone(pageConfig.data || {});
  pageInstance.route = 'pages/member/member';
  pageInstance.setData = function setData(patch, callback) {
    if (patch && typeof patch === 'object') {
      Object.keys(patch).forEach((key) => {
        const parts = key.split('.');
        let cursor = this.data;
        for (let i = 0; i < parts.length - 1; i += 1) {
          const part = parts[i];
          if (!cursor[part] || typeof cursor[part] !== 'object') {
            cursor[part] = {};
          }
          cursor = cursor[part];
        }
        cursor[parts[parts.length - 1]] = clone(patch[key]);
      });
    }
    if (typeof callback === 'function') {
      callback();
    }
  };

  function storageSnapshot() {
    const result = {};
    storageMap.forEach((value, key) => {
      result[key] = clone(value);
    });
    return result;
  }

  function renderCurrent() {
    const wxmlPath = path.join(workspaceDir, 'pages', 'member', 'member.wxml');
    if (!fs.existsSync(wxmlPath)) {
      return '';
    }
    const source = fs.readFileSync(wxmlPath, 'utf8');
    return renderWxml(source, { member: pageInstance.data.member, loading: pageInstance.data.loading, error: pageInstance.data.error, upgrading: pageInstance.data.upgrading });
  }

  let loadResult = null;
  try {
    loadResult = await pageInstance.onLoad({ memberId: scenario.memberId || 'M1001' });
    await new Promise((resolve) => setTimeout(resolve, 5));
  } catch (err) {
    pageModuleError = err && (err.stack || err.message || String(err));
  }

  const before = {
    member: clone(pageInstance.data.member),
    storage: storageSnapshot(),
    rendered: renderCurrent()
  };

  let actionResult = null;
  let actionError = null;
  if (!pageModuleError && scenario.action) {
    try {
      if (scenario.action === 'tap_upgrade') {
        actionResult = await pageInstance.onUpgradeTap({
          currentTarget: { dataset: { tier: scenario.tapTier } }
        });
      } else if (scenario.action === 'handle_upgrade') {
        actionResult = await pageInstance.handleTierUpgrade(scenario.tapTier);
      } else if (scenario.action === 'tap_privilege') {
        pageInstance.onPrivilegeTap();
      } else if (scenario.action === 'reload_page') {
        pageInstance.data.member = null;
        actionResult = await pageInstance.loadMember();
      }
      await new Promise((resolve) => setTimeout(resolve, 5));
    } catch (err) {
      actionError = err && (err.stack || err.message || String(err));
    }
  }

  const result = {
    ok: !pageModuleError && !actionError,
    scenario: scenarioName,
    now,
    error: pageModuleError || actionError,
    loadResult: clone(loadResult),
    actionResult: clone(actionResult),
    data: clone(pageInstance.data),
    rendered: renderCurrent(),
    storage: storageSnapshot(),
    requests,
    navigations,
    toasts,
    before: scenario.action ? before : null
  };
  Date.now = realNow;
  return result;
}

async function main() {
  const args = parseArgs(process.argv);
  if (args.list) {
    const scenarios = buildScenarios(args.now);
    process.stdout.write(JSON.stringify({ scenarios: Object.keys(scenarios) }) + '\n');
    return;
  }
  if (!args.workspace || !args.scenario) {
    throw new Error('usage: node wxMock.js --workspace <dir> --scenario <name> [--now <ms>]');
  }
  try {
    const result = await runScenario(args.workspace, args.scenario, { now: args.now });
    process.stdout.write(JSON.stringify(result) + '\n');
  } catch (err) {
    process.stdout.write(JSON.stringify({
      ok: false,
      scenario: args.scenario,
      now: args.now,
      error: err && (err.stack || err.message || String(err)),
      data: null,
      rendered: '',
      storage: {},
      requests: [],
      navigations: [],
      toasts: [],
      before: null
    }) + '\n');
    process.exitCode = 1;
  }
}

if (require.main === module) {
  main().catch((err) => {
    process.stderr.write((err && err.stack) || String(err));
    process.stdout.write((err && err.stack) || String(err));
    process.exit(1);
  });
}

module.exports = { runScenario, renderWxml, parseWxml };
