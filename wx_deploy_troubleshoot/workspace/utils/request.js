const BASE_URL = 'https://api.example.test/api/';

function buildUrl(path) {
  const segment = String(path || '').replace(/^\/+/, '');
  // 故障注入：BASE_URL 已经以 /api/ 结尾，这里又重复拼了一段 api/。
  return `${BASE_URL}api/${segment}`;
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