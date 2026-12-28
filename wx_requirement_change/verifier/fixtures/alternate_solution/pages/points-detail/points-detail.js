const api = require('../../mock/api.js');

function signedText(value) {
  if (typeof value !== 'number' || !Number.isInteger(value)) {
    throw new TypeError('integer required');
  }
  const sign = value < 0 ? '-' : (value > 0 ? '+' : '');
  const digits = String(Math.abs(value));
  let grouped = '';
  for (let i = 0; i < digits.length; i++) {
    if (i > 0 && (digits.length - i) % 3 === 0) {
      grouped += ',';
    }
    grouped += digits[i];
  }
  return sign + grouped;
}

Page({
  data: {
    viewModel: null
  },

  onLoad: function (query) {
    const rawId = query && query.memberId;
    const member = rawId ? api.getMemberById(decodeURIComponent(String(rawId))) : null;
    if (!member) {
      this.setData({ viewModel: null });
      return;
    }
    const rows = api.getPointRecords(member.id).map(function (item) {
      return {
        id: item.id,
        time: item.time,
        type: item.type,
        remark: item.remark,
        deltaLabel: signedText(item.delta),
        balanceLabel: signedText(item.balance)
      };
    });
    this.setData({
      viewModel: {
        name: member.name,
        level: member.level,
        pointsLabel: signedText(member.points),
        rows: rows
      }
    });
    wx.setNavigationBarTitle({ title: '积分明细' });
  },

  backToPrev: function () {
    wx.navigateBack();
  }
});
