const api = require('../../mock/api.js');

Page({
  data: {
    member: null,
    notFound: false
  },

  onLoad: function (options) {
    const memberId = options && options.memberId;
    const member = api.getMemberById(memberId);
    this.setData({
      member: member,
      notFound: !member
    });
  },

  onTapPoints: function (event) {
    const id = event.currentTarget.dataset.id;
    wx.navigateTo({
      url: '/pages/points-detail/points-detail?memberId=' + encodeURIComponent(id)
    });
  },

  onBack: function () {
    wx.navigateBack();
  }
});
