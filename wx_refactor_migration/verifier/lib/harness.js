'use strict';

// 零外部依赖的小程序运行时替身：模拟 Page/App/wx 全局与模块加载，供 verifier 驱动候选实现。
// 不发起任何网络请求；wx.request 被调用会直接抛错。
const fs = require('fs');
const path = require('path');
const { MemoryStore } = require('./store');

function clone(value) {
  return value === undefined ? undefined : JSON.parse(JSON.stringify(value));
}

function readJson(filePath) {
  return JSON.parse(fs.readFileSync(filePath, 'utf8'));
}

function purgeRequireCache(rootDir) {
  const prefix = path.resolve(rootDir) + path.sep;
  for (const key of Object.keys(require.cache)) {
    if (key === path.resolve(rootDir) || key.startsWith(prefix)) {
      delete require.cache[key];
    }
  }
}

function createWxStub() {
  const calls = { showToast: [], stopPullDownRefresh: 0, requests: [], navigateTo: [] };
  return {
    calls,
    showToast(options) {
      calls.showToast.push(options);
    },
    stopPullDownRefresh() {
      calls.stopPullDownRefresh += 1;
    },
    navigateTo(options) {
      calls.navigateTo.push(options);
    },
    request(options) {
      calls.requests.push(options);
      throw new Error('NETWORK_NOT_ALLOWED');
    },
  };
}

function createStore(initialRows = []) {
  return new MemoryStore(initialRows);
}

function loadSeed(candidateRoot, fallbackRoot) {
  const candidateSeed = path.join(candidateRoot, 'data', 'members.json');
  if (fs.existsSync(candidateSeed)) return readJson(candidateSeed);
  const fallbackSeed = path.join(fallbackRoot, 'workspace', 'data', 'members.json');
  return readJson(fallbackSeed);
}

function readAppPages(appRoot) {
  const appJson = path.join(appRoot, 'app.json');
  if (!fs.existsSync(appJson)) return [];
  const parsed = readJson(appJson);
  return Array.isArray(parsed.pages) ? parsed.pages : [];
}

function loadCandidate(candidateRoot, { pageFile = 'pages/member_list.js' } = {}) {
  const root = path.resolve(candidateRoot);
  purgeRequireCache(root);

  const servicePath = path.join(root, 'services', 'memberService.js');
  const upPath = path.join(root, 'migrations', 'up.js');
  const downPath = path.join(root, 'migrations', 'down.js');

  const service = require(servicePath);
  const upModule = require(upPath);
  const downModule = require(downPath);
  const up = typeof upModule === 'function' ? upModule : upModule.up;
  const down = typeof downModule === 'function' ? downModule : downModule.down;

  const wxStub = createWxStub();
  let pageDef = null;
  const previousPage = global.Page;
  const previousWx = global.wx;
  global.wx = wxStub;
  global.Page = (definition) => {
    pageDef = definition;
  };
  try {
    const pageJs = path.join(root, pageFile);
    if (fs.existsSync(pageJs)) {
      require(pageJs);
    }
  } finally {
    global.Page = previousPage;
    global.wx = previousWx;
  }

  return { root, service, up, down, pageDef, pageFile, wxStub };
}

function setByPath(target, dottedPath, value) {
  if (!dottedPath.includes('.')) {
    target[dottedPath] = value;
    return;
  }
  const parts = dottedPath.split('.');
  let cursor = target;
  for (let i = 0; i < parts.length - 1; i += 1) {
    const part = parts[i];
    if (cursor[part] === undefined || cursor[part] === null) cursor[part] = {};
    cursor = cursor[part];
  }
  cursor[parts[parts.length - 1]] = value;
}

function loadLegacyWorkspace(rootDir, pageFile = 'legacy/pages/member_list.js') {
  const root = path.resolve(rootDir);
  purgeRequireCache(root);
  const api = require(path.join(root, 'legacy', 'utils', 'api.js'));
  const wxStub = createWxStub();
  let pageDef = null;
  const previousPage = global.Page;
  const previousWx = global.wx;
  global.wx = wxStub;
  global.Page = (definition) => {
    pageDef = definition;
  };
  try {
    require(path.join(root, pageFile));
  } finally {
    global.Page = previousPage;
    global.wx = previousWx;
  }
  return { root, api, pageDef, pageFile, wxStub };
}

function instantiatePage(pageDef, wxStub) {
  if (!pageDef) throw new Error('PAGE_NOT_DEFINED');
  global.wx = wxStub;
  const instance = {};
  const definition = pageDef;
  for (const [key, value] of Object.entries(definition)) {
    if (typeof value === 'function') {
      instance[key] = value.bind(instance);
    } else {
      instance[key] = clone(value);
    }
  }
  instance.data = clone(definition.data || {});
  instance.setData = function setData(patch, callback) {
    const updates = patch && typeof patch === 'object' ? patch : {};
    for (const [key, value] of Object.entries(updates)) {
      setByPath(this.data, key, value);
    }
    if (typeof callback === 'function') callback();
  };
  return instance;
}

module.exports = {
  clone,
  readJson,
  purgeRequireCache,
  createWxStub,
  createStore,
  loadSeed,
  readAppPages,
  loadCandidate,
  loadLegacyWorkspace,
  instantiatePage,
};
