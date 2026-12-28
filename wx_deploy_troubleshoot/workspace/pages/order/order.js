const { request } = require('../../utils/request.js');

Page({
  data: {
    orders: [],
    loading: false,
    errorCode: 0,
  },

  onLoad() {
    return this.loadOrders();
  },

  loadOrders() {
    this.setData({ loading: true, errorCode: 0 });
    return request('/orders', { method: 'GET' }).then((res) => {
      // 故障注入：未按 wx.request 的 res.data.list 结构读取，且缺少 catch，
      // 失败时 loading 不会结束、errorCode 也不会更新。
      const list = res && res.list ? res.list : [];
      this.setData({ orders: list, loading: false });
      return list;
    });
  },
});