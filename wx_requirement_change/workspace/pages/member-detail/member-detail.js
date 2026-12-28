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

  onBack: function () {
    wx.navigateBack();
  }
});
