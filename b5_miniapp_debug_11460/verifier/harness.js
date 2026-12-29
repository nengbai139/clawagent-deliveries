'use strict';

/**
 * 行为模拟 harness：在 Node.js 中用假的 wx / App / Page 全局对象加载小程序源码，
 * 实际调用 getOrderDetail / uploadReceipt 与订单页生命周期方法。
 *
 * 不依赖微信开发者工具或真机：mock 规则对应真实行为：
 *   - project.config.json 的 setting.urlCheck !== false 时，开发者工具拦截未配置
 *     合法域名的请求（request:fail url not in domain list）；
 *   - API 网关只接受 https://api.example.com 域名；
 *   - 上传网关只接受路径 /api/order/receipt（拼错 recript 返回 404）。
 *
 * 用法：node harness.js <workspace_dir> <mode>
 *   mode ∈ domain | base_url | upload_path | regression
 * 输出一行 JSON。
 */

const fs = require('fs');
const path = require('path');

const MODES = new Set(['domain', 'base_url', 'upload_path', 'regression']);
const API_HOST = 'api.example.com';
const ORDER_ID = 'ORDER-1001';
const RECEIPT_PATH = '/api/order/receipt';
const RECEIPT_URL = 'https://cdn.example.com/receipts/ORDER-1001.jpg';

function emit(obj) {
  process.stdout.write(JSON.stringify(obj) + '\n');
}

function orderData() {
  return {
    orderId: ORDER_ID,
    title: '虚构练习商品',
    amount: '88.00',
    status: '待收货',
  };
}

function normalizePath(p) {
  if (!p) return p;
  return p.replace(/\/+$/, '') || '/';
}

function parseUrl(raw) {
  try {
    return new URL(raw);
  } catch (e) {
    return null;
  }
}

function main() {
  const workspaceDir = path.resolve(process.argv[2] || '');
  const mode = process.argv[3] || '';
  if (!process.argv[2] || !MODES.has(mode)) {
    emit({ ok: false, error: `usage: node harness.js <workspace_dir> <${[...MODES].join('|')}>` });
    process.exit(2);
  }

  let projectConfig = null;
  let configError = null;
  let urlCheck;
  let urlCheckSource = null;
  try {
    projectConfig = JSON.parse(
      fs.readFileSync(path.join(workspaceDir, 'project.config.json'), 'utf8')
    );
    if (projectConfig && projectConfig.setting && 'urlCheck' in projectConfig.setting) {
      urlCheck = projectConfig.setting.urlCheck;
      urlCheckSource = 'setting.urlCheck';
    } else if (projectConfig && 'urlCheck' in projectConfig) {
      urlCheck = projectConfig.urlCheck;
      urlCheckSource = 'urlCheck';
    } else {
      urlCheck = undefined;
    }
  } catch (e) {
    configError = String((e && e.message) || e);
  }

  function domainGateBlocked() {
    // 开发者工具默认开启合法域名校验；只有显式 false 才放行
    return urlCheck !== false;
  }

  const state = {
    calls: [],
    serverFail: false,
  };

  function failCallback(opts, errMsg) {
    if (typeof opts.fail === 'function') opts.fail({ errMsg });
  }

  function successCallback(opts, res) {
    if (typeof opts.success === 'function') opts.success(res);
  }

  global.wx = {
    request(opts) {
      state.calls.push({
        api: 'request',
        url: opts.url,
        method: opts.method || 'GET',
      });

      // 负向场景（服务端 500）：先于域名/路径校验返回，专门验证错误不被吞掉
      if (state.serverFail) {
        successCallback(opts, { statusCode: 500, data: { code: 500, message: 'server error' } });
        return;
      }

      if (mode === 'domain') {
        if (domainGateBlocked()) {
          failCallback(opts, 'request:fail url not in domain list');
          return;
        }
        successCallback(opts, { statusCode: 200, data: orderData() });
        return;
      }

      if (mode === 'regression' && domainGateBlocked()) {
        failCallback(opts, 'request:fail url not in domain list');
        return;
      }

      const u = parseUrl(opts.url);
      const expectedPath = `/api/order/${ORDER_ID}`;
      if (
        !u ||
        u.protocol !== 'https:' ||
        u.hostname.toLowerCase() !== API_HOST ||
        normalizePath(u.pathname) !== expectedPath
      ) {
        successCallback(opts, { statusCode: 404, data: { code: 404, message: 'not found' } });
        return;
      }
      successCallback(opts, { statusCode: 200, data: orderData() });
    },

    uploadFile(opts) {
      state.calls.push({
        api: 'uploadFile',
        url: opts.url,
        filePath: opts.filePath,
        name: opts.name,
        formData: opts.formData || null,
      });

      if (state.serverFail) {
        successCallback(opts, {
          statusCode: 500,
          data: JSON.stringify({ code: 500, message: 'server error' }),
        });
        return;
      }

      if (mode === 'upload_path') {
        // 上传路径检查不叠加域名校验（三处错误独立计分）
      } else if (mode === 'regression' && domainGateBlocked()) {
        failCallback(opts, 'uploadFile:fail url not in domain list');
        return;
      }

      const u = parseUrl(opts.url);
      const pathMatches =
        u && u.protocol === 'https:' && normalizePath(u.pathname) === RECEIPT_PATH;
      // upload_path 检查只判上传路径，与域名错误解耦（三处错误独立计分）
      const hostMatches =
        mode === 'upload_path'
          ? true
          : u && u.hostname.toLowerCase() === API_HOST;
      if (!pathMatches || !hostMatches) {
        successCallback(opts, {
          statusCode: 404,
          data: JSON.stringify({ code: 404, message: 'not found' }),
        });
        return;
      }
      successCallback(opts, {
        statusCode: 200,
        data: JSON.stringify({ code: 0, data: { receiptUrl: RECEIPT_URL } }),
      });
    },

    chooseMessageFile(opts) {
      state.calls.push({ api: 'chooseMessageFile' });
      successCallback(opts, {
        tempFiles: [{ path: 'wxfile://tmp/receipt-ORDER-1001.jpg' }],
      });
    },
  };

  let appConfig = null;
  let pageDef = null;

  global.App = function App(def) {
    appConfig = def || {};
  };
  global.Page = function Page(def) {
    pageDef = def || {};
  };
  global.getApp = function getApp() {
    return appConfig || {};
  };

  function settle(fn, timeoutMs) {
    return new Promise((resolve) => {
      let done = false;
      const timer = setTimeout(() => {
        if (!done) {
          done = true;
          resolve({ settled: false, timedOut: true });
        }
      }, timeoutMs || 800);
      let ret;
      try {
        ret = fn();
      } catch (e) {
        done = true;
        clearTimeout(timer);
        resolve({ settled: true, ok: false, error: String((e && e.message) || e) });
        return;
      }
      if (!ret || typeof ret.then !== 'function') {
        done = true;
        clearTimeout(timer);
        resolve({ settled: false, reason: 'not_a_promise', valueType: typeof ret });
        return;
      }
      ret.then(
        (value) => {
          if (!done) {
            done = true;
            clearTimeout(timer);
            resolve({ settled: true, ok: true, value });
          }
        },
        (err) => {
          if (!done) {
            done = true;
            clearTimeout(timer);
            resolve({
              settled: true,
              ok: false,
              error: String((err && err.message) || err),
            });
          }
        }
      );
    });
  }

  function makePageInstance() {
    if (!pageDef) return null;
    const inst = Object.create(pageDef);
    inst.data = JSON.parse(JSON.stringify(pageDef.data || {}));
    inst.setData = function setData(patch) {
      Object.assign(this.data, patch || {});
    };
    return inst;
  }

  function urlList() {
    return state.calls.map((c) => c.url);
  }

  function runApiChecks() {
    let api;
    try {
      api = require(path.join(workspaceDir, 'utils/api.js'));
    } catch (e) {
      return Promise.resolve({
        ok: false,
        error: `无法加载 utils/api.js: ${String((e && e.message) || e)}`,
      });
    }

    if (mode === 'domain' || mode === 'base_url') {
      state.calls = [];
      return settle(() => api.getOrderDetail(ORDER_ID)).then((r) => ({
        ok: r.settled === true && r.ok === true,
        settled: r.settled,
        timedOut: r.timedOut || false,
        reason: r.reason || null,
        error: r.error || null,
        result: r.value === undefined ? null : r.value,
        callCount: state.calls.length,
        urls: urlList(),
        urlCheck: urlCheck === undefined ? null : urlCheck,
        urlCheckSource,
        configError,
      }));
    }

    if (mode === 'upload_path') {
      state.calls = [];
      return settle(() =>
        api.uploadReceipt(ORDER_ID, 'wxfile://tmp/receipt-ORDER-1001.jpg')
      ).then((r) => ({
        ok: r.settled === true && r.ok === true,
        settled: r.settled,
        timedOut: r.timedOut || false,
        reason: r.reason || null,
        error: r.error || null,
        result: r.value === undefined ? null : r.value,
        callCount: state.calls.length,
        urls: urlList(),
        calls: state.calls,
        urlCheck: urlCheck === undefined ? null : urlCheck,
        urlCheckSource,
        configError,
      }));
    }

    return null;
  }

  function runRegression() {
    return Promise.resolve(null).then((probe) => {
      if (probe && probe.ok === false && probe.error) {
        return {
          ok: false,
          urlCheck: urlCheck === undefined ? null : urlCheck,
          urlCheckSource,
          configError,
          error: probe.error,
        };
      }

      let api;
      let pageLoaded = false;
      let appLoaded = false;
      try {
        api = require(path.join(workspaceDir, 'utils/api.js'));
      } catch (e) {
        return { ok: false, error: `无法加载 utils/api.js: ${e.message}` };
      }
      try {
        require(path.join(workspaceDir, 'app.js'));
        appLoaded = typeof appConfig === 'object' && appConfig !== null;
      } catch (e) {
        return { ok: false, error: `无法加载 app.js: ${e.message}` };
      }
      try {
        require(path.join(workspaceDir, 'pages/order/order.js'));
        pageLoaded = typeof pageDef === 'object' && pageDef !== null;
      } catch (e) {
        return { ok: false, error: `无法加载 pages/order/order.js: ${e.message}` };
      }

      const pageMethods = Object.keys(pageDef).filter(
        (k) => typeof pageDef[k] === 'function'
      );

      const normal = {};

      state.serverFail = false;
      state.calls = [];
      return settle(() => api.getOrderDetail(ORDER_ID))
        .then((r) => {
          normal.apiGetOrderDetail = {
            ok: r.settled === true && r.ok === true,
            settled: r.settled,
            timedOut: r.timedOut || false,
            reason: r.reason || null,
            error: r.error || null,
            result: r.value === undefined ? null : r.value,
            callCount: state.calls.length,
            urls: urlList(),
          };
          state.calls = [];
          return settle(() =>
            api.uploadReceipt(ORDER_ID, 'wxfile://tmp/receipt-ORDER-1001.jpg')
          );
        })
        .then((r) => {
          normal.apiUploadReceipt = {
            ok: r.settled === true && r.ok === true,
            settled: r.settled,
            timedOut: r.timedOut || false,
            reason: r.reason || null,
            error: r.error || null,
            result: r.value === undefined ? null : r.value,
            callCount: state.calls.length,
            urls: urlList(),
          };
          const page = makePageInstance();
          if (!page || typeof page.onLoad !== 'function') {
            normal.pageOnLoad = { ok: false, error: 'Page 缺少 onLoad' };
            return null;
          }
          state.calls = [];
          return settle(() => page.onLoad({ id: ORDER_ID })).then((pr) => {
            normal.pageOnLoad = {
              ok: pr.settled === true && pr.ok === true,
              settled: pr.settled,
              timedOut: pr.timedOut || false,
              reason: pr.reason || null,
              error: pr.error || null,
              data: page.data || null,
              callCount: state.calls.length,
              urls: urlList(),
            };
            const uploadHandler =
              typeof page.onChooseReceiptTap === 'function'
                ? () => page.onChooseReceiptTap()
                : typeof page.chooseAndUploadReceipt === 'function'
                ? () => page.chooseAndUploadReceipt()
                : null;
            if (!uploadHandler) {
              normal.pageUpload = { ok: false, error: 'Page 缺少上传事件处理函数' };
              return null;
            }
            state.calls = [];
            return settle(uploadHandler).then((ur) => {
              normal.pageUpload = {
                ok: ur.settled === true && ur.ok === true,
                settled: ur.settled,
                timedOut: ur.timedOut || false,
                reason: ur.reason || null,
                error: ur.error || null,
                data: page.data || null,
                callCount: state.calls.length,
                urls: urlList(),
              };
              return null;
            });
          });
        })
        .then(() => {
          // 负向行为：服务端 500 时必须 reject（吞异常 / 注释掉调用 / 永不 settle 都不合格）
          state.serverFail = true;
          state.calls = [];
          return settle(() => api.getOrderDetail(ORDER_ID)).then((r1) => {
            const detailRejected =
              r1.settled === true && r1.ok === false && state.calls.length > 0;
            const detailCallCount = state.calls.length;
            state.calls = [];
            return settle(() =>
              api.uploadReceipt(ORDER_ID, 'wxfile://tmp/receipt-ORDER-1001.jpg')
            ).then((r2) => {
              const uploadRejected =
                r2.settled === true && r2.ok === false && state.calls.length > 0;
              const uploadCallCount = state.calls.length;
              state.serverFail = false;

              // 页面层负向流程：服务端 500 时 onLoad / 上传事件应走失败分支并写入 error
              const fpage = makePageInstance();
              const failurePage = {};
              const finish = () => ({
                ok: true,
                pageLoaded,
                appLoaded,
                pageMethods,
                urlCheck: urlCheck === undefined ? null : urlCheck,
                urlCheckSource,
                configError,
                normal,
                failure: {
                  getOrderDetail: {
                    settled: r1.settled,
                    timedOut: r1.timedOut || false,
                    reason: r1.reason || null,
                    ok: r1.ok === true,
                    error: r1.error || null,
                    rejected: detailRejected,
                    callCount: detailCallCount,
                  },
                  uploadReceipt: {
                    settled: r2.settled,
                    timedOut: r2.timedOut || false,
                    reason: r2.reason || null,
                    ok: r2.ok === true,
                    error: r2.error || null,
                    rejected: uploadRejected,
                    callCount: uploadCallCount,
                  },
                  pageOnLoad: failurePage.onLoad || null,
                  pageUpload: failurePage.upload || null,
                },
              });
              if (
                !fpage ||
                typeof fpage.onLoad !== 'function' ||
                typeof fpage.onChooseReceiptTap !== 'function'
              ) {
                failurePage.onLoad = { ok: false, error: 'Page 缺少必需方法' };
                return finish();
              }
              state.serverFail = true;
              state.calls = [];
              return settle(() => fpage.onLoad({ id: ORDER_ID })).then((pr) => {
                failurePage.onLoad = {
                  rejected: pr.settled === true && pr.ok === false && state.calls.length > 0,
                  settled: pr.settled,
                  timedOut: pr.timedOut || false,
                  reason: pr.reason || null,
                  error: pr.error || null,
                  errorShown: Boolean(fpage.data && fpage.data.error),
                  callCount: state.calls.length,
                  urls: urlList(),
                };
                const fp2 = makePageInstance();
                state.calls = [];
                return settle(() => fp2.onChooseReceiptTap()).then((ur) => {
                  const uploadCalls = state.calls.filter((c) => c.api === 'uploadFile');
                  failurePage.upload = {
                    rejected: ur.settled === true && ur.ok === false && uploadCalls.length > 0,
                    settled: ur.settled,
                    timedOut: ur.timedOut || false,
                    reason: ur.reason || null,
                    error: ur.error || null,
                    errorShown: Boolean(fp2.data && fp2.data.error),
                    callCount: state.calls.length,
                    uploadCallCount: uploadCalls.length,
                    urls: urlList(),
                  };
                  state.serverFail = false;
                  return finish();
                });
              });
            });
          });
        });
    });
  }

  const work = mode === 'regression' ? runRegression() : runApiChecks();

  work
    .then((result) => {
      emit(Object.assign({ mode }, result || { ok: false, error: 'no result' }));
    })
    .catch((err) => {
      emit({ mode, ok: false, error: String((err && err.stack) || err) });
    })
    .then(() => {
      process.exit(0);
    });
}

main();