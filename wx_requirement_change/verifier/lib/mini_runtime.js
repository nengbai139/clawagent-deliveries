'use strict';

const fs = require('fs');
const path = require('path');
const wxml = require('./wxml');

const PAGE_CONFIG_CACHE = new Map();
const APP_CONFIG_CACHE = new Map();

function cloneData(value) {
  if (Array.isArray(value)) {
    return value.map(cloneData);
  }
  if (value && typeof value === 'object') {
    const out = {};
    for (const key of Object.keys(value)) {
      out[key] = cloneData(value[key]);
    }
    return out;
  }
  return value;
}

function setByPath(target, keyPath, value) {
  const parts = String(keyPath).replace(/\[(\d+)\]/g, '.$1').split('.');
  let cursor = target;
  for (let i = 0; i < parts.length - 1; i++) {
    const part = parts[i];
    if (cursor[part] === null || cursor[part] === undefined || typeof cursor[part] !== 'object') {
      cursor[part] = {};
    }
    cursor = cursor[part];
  }
  cursor[parts[parts.length - 1]] = value;
}

function loadAppConfig(file) {
  const resolved = path.resolve(file);
  if (APP_CONFIG_CACHE.has(resolved)) {
    return APP_CONFIG_CACHE.get(resolved);
  }
  let captured = {};
  const previousApp = global.App;
  global.App = function (cfg) { captured = cfg || {}; };
  try {
    delete require.cache[resolved];
    require(resolved);
  } finally {
    global.App = previousApp;
  }
  APP_CONFIG_CACHE.set(resolved, captured);
  return captured;
}

function loadPageConfig(file) {
  const resolved = path.resolve(file);
  if (PAGE_CONFIG_CACHE.has(resolved)) {
    return PAGE_CONFIG_CACHE.get(resolved);
  }
  if (!fs.existsSync(resolved)) {
    throw new Error('page script not found: ' + resolved);
  }
  let captured = null;
  const previousPage = global.Page;
  global.Page = function (cfg) { captured = cfg; };
  try {
    delete require.cache[resolved];
    require(resolved);
  } finally {
    global.Page = previousPage;
  }
  if (!captured) {
    throw new Error('Page() was not called in ' + resolved);
  }
  PAGE_CONFIG_CACHE.set(resolved, captured);
  return captured;
}

class MiniRuntime {
  constructor(appDir) {
    this.appDir = path.resolve(appDir);
    const appJsonPath = path.join(this.appDir, 'app.json');
    this.appJson = JSON.parse(fs.readFileSync(appJsonPath, 'utf8'));
    this.pages = Array.isArray(this.appJson.pages) ? this.appJson.pages.slice() : [];
    this.stack = [];
    this.navigationLog = [];
    this.toastLog = [];
    this.titleLog = [];
    this.networkCalls = [];
    this.storage = new Map();
    this.appConfig = {};
    this.appInstance = {};
    if (fs.existsSync(path.join(this.appDir, 'app.js'))) {
      this.appConfig = loadAppConfig(path.join(this.appDir, 'app.js'));
    }
    this._bindGlobals();
  }

  _bindGlobals() {
    const self = this;
    global.wx = this._makeWx();
    global.getApp = function () { return self.appInstance; };
    global.getCurrentPages = function () {
      return self.stack.map(function (entry) { return entry.page; });
    };
  }

  _makeWx() {
    const self = this;
    function callback(opts, name, payload) {
      if (opts && typeof opts[name] === 'function') {
        opts[name](payload);
      }
    }
    return {
      navigateTo: function (opts) {
        self._navigate('navigateTo', opts && opts.url, opts);
      },
      redirectTo: function (opts) {
        self._navigate('redirectTo', opts && opts.url, opts);
      },
      reLaunch: function (opts) {
        self._navigate('reLaunch', opts && opts.url, opts);
      },
      switchTab: function (opts) {
        self._navigate('nav', opts && opts.url, opts);
      },
      navigateBack: function (opts) {
        self._navigateBack(opts && opts.delta ? opts.delta : 1, opts);
      },
      showToast: function (opts) {
        self.toastLog.push(opts || {});
        callback(opts, 'success', { errMsg: 'showToast:ok' });
        callback(opts, 'complete', { errMsg: 'showToast:ok' });
      },
      showLoading: function (opts) {
        callback(opts, 'success', { errMsg: 'showLoading:ok' });
      },
      hideLoading: function () {},
      setNavigationBarTitle: function (opts) {
        self.titleLog.push(opts || {});
        callback(opts, 'success', { errMsg: 'setNavigationBarTitle:ok' });
      },
      getStorageSync: function (key) {
        return self.storage.has(key) ? cloneData(self.storage.get(key)) : '';
      },
      setStorageSync: function (key, value) {
        self.storage.set(key, cloneData(value));
      },
      removeStorageSync: function (key) {
        self.storage.delete(key);
      },
      request: function (opts) {
        self.networkCalls.push(opts || {});
        callback(opts, 'fail', { errMsg: 'request:fail offline mock runtime' });
        callback(opts, 'complete', { errMsg: 'request:fail offline mock runtime' });
      },
      getSystemInfoSync: function () {
        return {
          platform: 'devtools',
          SDKVersion: '3.4.10',
          windowWidth: 375,
          windowHeight: 812
        };
      },
      createSelectorQuery: function () {
        const query = {
          select: function () { return query; },
          selectAll: function () { return query; },
          boundingClientRect: function (cb) { if (typeof cb === 'function') { cb({}); } return query; },
          exec: function (cb) { if (typeof cb === 'function') { cb([]); } }
        };
        return query;
      }
    };
  }

  _resolveUrl(url) {
    if (typeof url !== 'string' || !url) {
      throw new Error('navigation url must be a non-empty string');
    }
    const parts = url.split('?');
    const pathPart = parts[0];
    const queryPart = parts.slice(1).join('?');
    let route;
    if (pathPart.startsWith('/')) {
      route = pathPart.replace(/^\/+/, '');
    } else {
      const top = this._top();
      const baseDir = top ? top.route.split('/').slice(0, -1).join('/') : '';
      route = path.posix.normalize(path.posix.join('/', baseDir, pathPart)).replace(/^\/+/, '');
    }
    const query = {};
    const params = new URLSearchParams(queryPart);
    params.forEach(function (value, key) {
      query[key] = value;
    });
    return { route: route, query: query };
  }

  _top() {
    return this.stack.length ? this.stack[this.stack.length - 1] : null;
  }

  _instantiate(route) {
    const file = path.join(this.appDir, route + '.js');
    const config = loadPageConfig(file);
    const page = {
      route: route,
      options: {},
      data: cloneData(config.data || {})
    };
    for (const key of Object.keys(config)) {
      if (key === 'data') {
        continue;
      }
      const value = config[key];
      page[key] = typeof value === 'function' ? value : cloneData(value);
    }
    page.setData = function (patch, cb) {
      if (patch && typeof patch === 'object') {
        for (const key of Object.keys(patch)) {
          setByPath(page.data, key, patch[key]);
        }
      }
      if (typeof cb === 'function') {
        cb();
      }
    };
    return page;
  }

  _pushPage(route, query) {
    const page = this._instantiate(route);
    page.options = query || {};
    const entry = { route: route, query: query || {}, page: page };
    this.stack.push(entry);
    if (typeof page.onLoad === 'function') {
      page.onLoad(query || {});
    }
    if (typeof page.onShow === 'function') {
      page.onShow();
    }
    if (typeof page.onReady === 'function') {
      page.onReady();
    }
    return entry;
  }

  launch(route, query) {
    this._bindGlobals();
    const normalized = String(route).replace(/^\/+/, '').split('?')[0];
    if (!this.pages.includes(normalized)) {
      throw new Error('route not registered in app.json: ' + normalized);
    }
    this.stack = [];
    this._pushPage(normalized, query || {});
    return this._top().page;
  }

  _navigate(kind, url, opts) {
    this._bindGlobals();
    const resolved = this._resolveUrl(url);
    this.navigationLog.push({
      type: kind,
      url: url,
      route: resolved.route,
      query: resolved.query
    });
    if (!this.pages.includes(resolved.route)) {
      const message = 'route not registered in app.json: ' + resolved.route;
      if (opts && typeof opts.fail === 'function') {
        opts.fail({ errMsg: kind + ':fail ' + message });
      }
      throw new Error('wx.' + kind + ': ' + message);
    }
    const previous = this._top();
    if (kind === 'reLaunch') {
      while (this.stack.length) {
        const popped = this.stack.pop();
        if (typeof popped.page.onUnload === 'function') {
          popped.page.onUnload();
        }
      }
      this._pushPage(resolved.route, resolved.query);
    } else if (kind === 'redirectTo') {
      if (previous) {
        this.stack.pop();
        if (typeof previous.page.onUnload === 'function') {
          previous.page.onUnload();
        }
      }
      this._pushPage(resolved.route, resolved.query);
    } else {
      if (previous && typeof previous.page.onHide === 'function') {
        previous.page.onHide();
      }
      this._pushPage(resolved.route, resolved.query);
    }
    if (opts && typeof opts.success === 'function') {
      opts.success({ errMsg: kind + ':ok' });
    }
    if (opts && typeof opts.complete === 'function') {
      opts.complete({ errMsg: kind + ':ok' });
    }
  }

  _navigateBack(delta, opts) {
    this._bindGlobals();
    const steps = Math.max(1, Math.floor(Number(delta) || 1));
    if (this.stack.length <= 1) {
      if (opts && typeof opts.fail === 'function') {
        opts.fail({ errMsg: 'navigateBack:fail cannot navigate back at first page' });
      }
      return;
    }
    for (let i = 0; i < steps && this.stack.length > 1; i++) {
      const popped = this.stack.pop();
      if (typeof popped.page.onUnload === 'function') {
        popped.page.onUnload();
      }
    }
    const top = this._top();
    if (top && typeof top.page.onShow === 'function') {
      top.page.onShow();
    }
    this.navigationLog.push({ type: 'navigateBack', delta: steps });
    if (opts && typeof opts.success === 'function') {
      opts.success({ errMsg: 'navigateBack:ok' });
    }
    if (opts && typeof opts.complete === 'function') {
      opts.complete({ errMsg: 'navigateBack:ok' });
    }
  }

  currentPage() {
    const top = this._top();
    return top ? top.page : null;
  }

  currentRoute() {
    const top = this._top();
    return top ? top.route : null;
  }

  currentQuery() {
    const top = this._top();
    return top ? top.query : null;
  }

  render() {
    const top = this._top();
    if (!top) {
      throw new Error('no page is currently loaded');
    }
    const file = path.join(this.appDir, top.route + '.wxml');
    if (!fs.existsSync(file)) {
      throw new Error('page template not found: ' + file);
    }
    return wxml.renderFile(file, top.page.data);
  }

  findTapNodes(match) {
    const rendered = this.render();
    if (typeof match === 'function') {
      return rendered.taps.filter(function (node) { return match(node, rendered); });
    }
    return rendered.taps.filter(function (node) { return node.compact.includes(match); });
  }

  tap(match, options) {
    this._bindGlobals();
    const opts = options || {};
    const top = this._top();
    if (!top) {
      throw new Error('no page is currently loaded');
    }
    const matches = this.findTapNodes(match);
    if (!matches.length) {
      throw new Error('no tappable node matched: ' + match);
    }
    const target = matches[opts.index || 0];
    const event = {
      type: 'tap',
      currentTarget: {
        id: target.attrs.id || '',
        dataset: cloneData(target.dataset)
      },
      target: {
        id: target.attrs.id || '',
        dataset: cloneData(target.dataset)
      },
      detail: { x: 0, y: 0 }
    };
    if (target.handler) {
      const handler = top.page[target.handler];
      if (typeof handler !== 'function') {
        throw new Error('tap handler not found on page: ' + target.handler);
      }
      handler.call(top.page, event);
    } else if (target.tag === 'navigator') {
      if (target.openType === 'redirect') {
        this._navigate('redirectTo', target.url, {});
      } else if (target.openType === 'navigateBack') {
        this._navigateBack(1, {});
      } else {
        this._navigate('navigateTo', target.url, {});
      }
    } else {
      throw new Error('tapped node has no handler');
    }
    return target;
  }
}

module.exports = {
  MiniRuntime: MiniRuntime,
  cloneData: cloneData
};
