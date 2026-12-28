const api = require('../../mock/api.js');

Page({
  data: {
    members: []
  },

  onLoad: function () {
    this.setData({
      members: api.getMembers()
    });
  },

  onTapMember: function (event) {
    const id = event.currentTarget.dataset.id;
    wx.navigateTo({
      url: '/pages/member-detail/member-detail?memberId=' + encodeURIComponent(id)
    });
  }
});
