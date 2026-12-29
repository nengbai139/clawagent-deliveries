App({
  globalData: {
    apiBaseUrl: 'http://127.0.0.1:8000',
  },
  onLaunch() {
    if (typeof wx === 'undefined') {
      return;
    }
    const existing = wx.getStorageSync('access_token');
    if (existing) {
      return;
    }
    // 本地联调用：向后端换取临时令牌（无外部鉴权服务）
    wx.request({
      url: this.globalData.apiBaseUrl + '/auth/token',
      method: 'POST',
      data: { username: 'miniprogram-user' },
      success: (res) => {
        if (res && res.statusCode === 200 && res.data && res.data.access_token) {
          wx.setStorageSync('access_token', res.data.access_token);
        }
      },
    });
  },
});
