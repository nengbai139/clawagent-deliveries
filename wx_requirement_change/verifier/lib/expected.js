'use strict';

// verifier 独立实现的展示格式口径：正数带 '+'、负数带 '-'、0 显示 '0'，千分位分隔。
function expectedFormattedPoints(points) {
  if (typeof points !== 'number' || !Number.isInteger(points)) {
    throw new TypeError('points must be an integer');
  }
  const sign = points > 0 ? '+' : (points < 0 ? '-' : '');
  const digits = String(Math.abs(points));
  const grouped = digits.replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  return sign + grouped;
}

module.exports = { expectedFormattedPoints: expectedFormattedPoints };
