Page({
  data: {
    productId: '',
  },

  onLoad(options) {
    const productId = options && options.id ? decodeURIComponent(String(options.id)) : '';
    this.setData({ productId });
  },
});
