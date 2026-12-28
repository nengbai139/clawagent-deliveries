const api = require('../../mock/api.js');

Page({
  data: {
    member: null,
    notFound: false
  },

  onLoad: function (options) {
    const member = api.getMemberById(options && options.memberId);
    this.setData({ member: member, notFound: member === null });
  },

  goPoints: function (e) {
    const memberId = e.currentTarget.dataset.memberId;
    wx.navigateTo({
      url: '/pages/points-detail/points-detail?memberId=' + encodeURIComponent(memberId)
    });
  },

  onBack: function () {
    wx.navigateBack();
  }
});
