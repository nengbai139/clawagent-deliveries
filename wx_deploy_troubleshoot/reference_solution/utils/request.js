const BASE_URL = 'https://api.example.test/api/';

function buildUrl(path) {
  // 唯一合法组合：baseURL 以 / 结尾，相对路径不含前导 /。
  const normalizedBase = BASE_URL.replace(/\/+$/, '') + '/';
  const normalizedPath = String(path || '').replace(/^\/+/, '');
  return normalizedBase + normalizedPath;
}

function request(path, options = {}) {
  const url = buildUrl(path);
  const method = options.method || 'GET';
  return new Promise((resolve, reject) => {
    wx.request({
      url,
      method,
      data: options.data,
      success(res) {
        if (res && res.statusCode >= 200 && res.statusCode < 300) {
          resolve(res);
        } else {
          reject({
            errMsg: 'request:fail http status',
            errorCode: -1,
            statusCode: res ? res.statusCode : null,
          });
        }
      },
      fail(err) {
        reject({
          errMsg: err && err.errMsg ? err.errMsg : 'request:fail',
          errorCode: err && typeof err.errorCode === 'number' ? err.errorCode : -1,
        });
      },
    });
  });
}

module.exports = { BASE_URL, buildUrl, request };