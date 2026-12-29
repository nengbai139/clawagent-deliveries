// 会员详情页本地缓存工具。
// 缓存记录统一包含：version / cached_at / expired_at（缓存过期时间上界，毫秒）。
// 读取时若 expired_at 缺失、剩余时间不足或已过期则返回 null 触发回源；
// 边界口径：expired_at 恰好等于当前时间时判为「未过期」。
const CACHE_KEY = 'member_detail_cache';
const CACHE_TTL_MS = 5 * 60 * 1000;

function getCache(now) {
  const current = typeof now === 'number' ? now : Date.now();
  let raw;
  try {
    raw = wx.getStorageSync(CACHE_KEY);
  } catch (err) {
    return null;
  }
  if (typeof raw === 'string' && raw.length > 0) {
    try {
      raw = JSON.parse(raw);
    } catch (err) {
      return null;
    }
  }
  if (!raw || typeof raw !== 'object') {
    return null;
  }
  if (typeof raw.expired_at !== 'number' || !isFinite(raw.expired_at)) {
    return null;
  }
  if (raw.expired_at < current) {
    return null;
  }
  return raw;
}

function setCache(record, now, ttlMs) {
  const current = typeof now === 'number' ? now : Date.now();
  const ttl = typeof ttlMs === 'number' ? ttlMs : CACHE_TTL_MS;
  const source = record && typeof record === 'object' ? record : {};
  const payload = Object.assign({}, source, {
    cached_at: current,
    expired_at: current + ttl
  });
  wx.setStorageSync(CACHE_KEY, payload);
  return payload;
}

function removeCache() {
  wx.removeStorageSync(CACHE_KEY);
}

module.exports = {
  CACHE_KEY,
  CACHE_TTL_MS,
  getCache,
  setCache,
  removeCache
};
