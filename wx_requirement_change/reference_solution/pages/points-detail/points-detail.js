const api = require('../../mock/api.js');
const format = require('../../utils/points-format.js');

Page({
  data: {
    member: null,
    records: [],
    pointsText: '',
    notFound: false
  },

  onLoad: function (options) {
    const memberId = options && options.memberId;
    this.loadMember(memberId);
  },

  loadMember: function (memberId) {
    const member = memberId ? api.getMemberById(memberId) : null;
    if (!member) {
      this.setData({
        member: null,
        records: [],
        pointsText: '',
        notFound: true
      });
      return;
    }
    const records = api.getPointRecords(memberId).map(function (record) {
      return Object.assign({}, record, {
        deltaText: format.formatPoints(record.delta),
        balanceText: format.formatPoints(record.balance)
      });
    });
    this.setData({
      member: member,
      records: records,
      pointsText: format.formatPoints(member.points),
      notFound: false
    });
  },

  onBack: function () {
    wx.navigateBack();
  }
});
