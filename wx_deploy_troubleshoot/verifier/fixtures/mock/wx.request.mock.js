// 虚构的 wx.request 本地 mock：
// - 只接受 https://api.example.test/api/orders（单一 /api/ 前缀）
// - 含 /api/api/ 或其他路径时触发 fail 回调，errorCode = -1
// - 种子订单全部为虚构数据，不含任何真实业务或个人信息

const SEED_ORDERS = [
  { orderId: 'ORD-1001', skuName: '虚构商品 A', qty: 2, unitPrice: 19.9, status: 'paid' },
  { orderId: 'ORD-1002', skuName: '虚构商品 B', qty: 1, unitPrice: 59.0, status: 'pending' },
  { orderId: 'ORD-1003', skuName: '虚构商品 C', qty: 5, unitPrice: 8.5, status: 'shipped' },
];

function isValidOrderUrl(url) {
  let parsed;
  try {
    parsed = new URL(String(url || ''));
  } catch (_err) {
    return false;
  }
  if (parsed.protocol !== 'https:') return false;
  if (parsed.hostname !== 'api.example.test') return false;
  if (parsed.pathname.includes('/api/api/')) return false;
  return parsed.pathname === '/api/orders';
}

function createMockWx(options = {}) {
  const seedOrders = Array.isArray(options.seedOrders) ? options.seedOrders : SEED_ORDERS;
  const forceFail = Boolean(options.forceFail);
  const calls = [];

  function request(opts = {}) {
    const url = String(opts.url || '');
    const method = opts.method || 'GET';
    const urlOk = isValidOrderUrl(url);
    const ok = urlOk && !forceFail;
    const record = {
      url,
      method,
      urlOk,
      ok,
      statusCode: null,
      errorCode: null,
      responseListLength: 0,
    };
    calls.push(record);

    if (!ok) {
      const error = {
        errMsg: urlOk ? 'request:fail simulated network error' : `request:fail invalid url ${url}`,
        errorCode: -1,
        errno: -1,
      };
      record.errorCode = -1;
      if (typeof opts.fail === 'function') opts.fail(error);
      if (typeof opts.complete === 'function') opts.complete(error);
      return;
    }

    const response = {
      statusCode: 200,
      data: {
        code: 0,
        list: seedOrders.map((order) => ({ ...order })),
      },
    };
    record.statusCode = response.statusCode;
    record.responseListLength = response.data.list.length;
    if (typeof opts.success === 'function') opts.success(response);
    if (typeof opts.complete === 'function') opts.complete(response);
  }

  return { calls, request };
}

function installMock(options = {}) {
  const mock = createMockWx(options);
  globalThis.wx = mock;
  return mock;
}

module.exports = {
  SEED_ORDERS,
  isValidOrderUrl,
  createMockWx,
  installMock,
};