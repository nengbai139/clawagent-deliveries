const { buildLevelPath, request } = require('../../utils/request');

Page({
  data: {
    openid: '',
    page: 1,
    size: 10,
    items: [],
    total: 0,
    totalPages: 0,
    error: '',
  },

  onLoad(options) {
    const openid =
      options && options.openid ? String(options.openid).trim() : '';
    this.setData({ openid });
    if (!openid) {
      this.setData({ error: '缺少 openid 参数' });
      return;
    }
    return this.loadLevel();
  },

  loadLevel() {
    const { openid, page, size } = this.data;
    return request(buildLevelPath(openid, page, size))
      .then((body) => {
        this.setData({
          items: (body && body.items) || [],
          total: (body && body.total) || 0,
          totalPages: (body && body.total_pages) || 0,
          error: '',
        });
      })
      .catch((err) => {
        this.setData({
          error: '加载失败：' + (err && err.message ? err.message : err),
        });
      });
  },
});
