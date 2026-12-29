const BASE_URL = 'http://127.0.0.1:8000';

/**
 * 拼装会员等级查询路径。
 * page 最小为 1，size 默认 10。
 */
function buildLevelPath(openid, page, size) {
  const safePage = Number.isInteger(page) && page > 0 ? page : 1;
  const safeSize = Number.isInteger(size) && size > 0 ? size : 10;
  return (
    '/level?openid=' +
    encodeURIComponent(String(openid || '')) +
    '&page=' +
    safePage +
    '&size=' +
    safeSize
  );
}

function authHeader() {
  const token = wx.getStorageSync('access_token') || '';
  return token ? { Authorization: 'Bearer ' + token } : {};
}

/**
 * 统一的 wx.request 封装，返回 Promise（成功 resolve 响应体 JSON）。
 */
function request(path, options) {
  const opts = options || {};
  const header = Object.assign({}, authHeader(), opts.headers || {});
  return new Promise((resolve, reject) => {
    wx.request({
      url: BASE_URL + path,
      method: opts.method || 'GET',
      data: opts.data,
      header,
      success(res) {
        if (res && res.statusCode >= 200 && res.statusCode < 300) {
          resolve(res.data);
        } else {
          const detail = res && res.data && res.data.detail;
          const message =
            (res && res.data && res.data.message) ||
            (detail && detail.message) ||
            'HTTP ' + (res && res.statusCode);
          reject(new Error(message));
        }
      },
      fail(err) {
        reject(new Error((err && err.errMsg) || 'network error'));
      },
    });
  });
}

module.exports = {
  BASE_URL,
  buildLevelPath,
  request,
};
