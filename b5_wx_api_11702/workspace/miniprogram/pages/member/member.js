Page({
  data: {
    openid: '',
  },

  onInput(e) {
    const value =
      e && e.detail && typeof e.detail.value === 'string' ? e.detail.value : '';
    this.setData({ openid: value.trim() });
  },

  onQuery() {
    // 待修复：跳转路径缺少 openid 参数，等级页拿不到查询条件
    wx.navigateTo({
      url: '/pages/level/level',
    });
  },
});
