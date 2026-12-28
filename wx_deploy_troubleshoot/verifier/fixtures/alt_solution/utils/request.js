const BASE_URL = 'https://api.example.test/api/';

function buildUrl(path) {
  // 等价实现：使用 URL 解析归一化基础路径与相对路径。
  const base = new URL(BASE_URL);
  const basePath = base.pathname.endsWith('/') ? base.pathname : `${base.pathname}/`;
  const relative = String(path || '').replace(/^\/+/, '');
  return new URL(basePath + relative, base.origin).toString();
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