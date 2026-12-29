// 会员接口服务：只做参数校验与 wx.request 封装，数据来自 mock 服务端。
const API_BASE = '/api/members';

const TIER_META = {
  basic: { tier_label: '普通会员', privileges: ['积分兑换'] },
  silver: { tier_label: '银卡会员', privileges: ['积分兑换', '生日礼遇'] },
  gold: { tier_label: '金卡会员', privileges: ['积分兑换', '生日礼遇', '专属客服'] },
  platinum: { tier_label: '铂金会员', privileges: ['积分兑换', '生日礼遇', '专属客服', '机场贵宾厅'] }
};
const TIER_ENUM = Object.keys(TIER_META);

function makeError(code, message, statusCode) {
  const err = new Error(message || code);
  err.code = code;
  err.statusCode = statusCode || 0;
  return err;
}

function request(options) {
  return new Promise((resolve, reject) => {
    wx.request({
      url: options.url,
      method: options.method || 'GET',
      data: options.data,
      header: { 'content-type': 'application/json' },
      success(res) {
        const statusCode = res && typeof res.statusCode === 'number' ? res.statusCode : 0;
        if (statusCode >= 200 && statusCode < 300) {
          const body = res.data;
          if (body && typeof body === 'object' && Object.prototype.hasOwnProperty.call(body, 'data')) {
            resolve(body.data);
          } else {
            resolve(body);
          }
          return;
        }
        const body = res && res.data && typeof res.data === 'object' ? res.data : {};
        reject(makeError(body.code || ('HTTP_' + statusCode), body.message || '请求失败', statusCode));
      },
      fail(err) {
        reject(makeError('NETWORK_ERROR', (err && err.errMsg) || '网络异常', 0));
      }
    });
  });
}

function getMember(memberId) {
  if (!memberId) {
    return Promise.reject(makeError('INVALID_MEMBER_ID', '缺少会员编号'));
  }
  return request({
    url: API_BASE + '/' + encodeURIComponent(memberId),
    method: 'GET'
  });
}

function upgradeTier(memberId, targetTier) {
  if (!memberId) {
    return Promise.reject(makeError('INVALID_MEMBER_ID', '缺少会员编号'));
  }
  if (TIER_ENUM.indexOf(targetTier) === -1) {
    return Promise.reject(makeError('INVALID_TIER', '不支持的会员等级'));
  }
  return request({
    url: API_BASE + '/' + encodeURIComponent(memberId) + '/tier',
    method: 'PUT',
    data: { tier: targetTier }
  });
}

module.exports = {
  getMember,
  upgradeTier,
  TIER_ENUM,
  TIER_META
};
