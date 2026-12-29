Page({
  data: {
    tier: ''
  },
  onLoad(options) {
    this.setData({ tier: (options && options.tier) || '' });
  }
});
