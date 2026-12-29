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
    const openid = (this.data.openid || '').trim();
    if (!openid) {
      if (typeof wx.showToast === 'function') {
        wx.showToast({ title: '请输入 openid', icon: 'none' });
      }
      return;
    }
    wx.navigateTo({
      url: '/pages/level/level?openid=' + encodeURIComponent(openid),
    });
  },
});
