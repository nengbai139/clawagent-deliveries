'use strict';

// 格式化积分展示值：正数带 '+'、负数带 '-'、0 显示 '0'，千分位分隔。
// 纯函数，不修改传入的原始数值。
function formatPoints(points) {
  if (typeof points !== 'number' || !Number.isFinite(points) || Math.floor(points) !== points) {
    throw new TypeError('points must be an integer');
  }
  const abs = Math.abs(points);
  const withSeparators = String(abs).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  if (points > 0) {
    return '+' + withSeparators;
  }
  if (points < 0) {
    return '-' + withSeparators;
  }
  return '0';
}

module.exports = {
  formatPoints: formatPoints
};
