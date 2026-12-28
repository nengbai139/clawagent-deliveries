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

  async loadOrders() {
    this.setData({ loading: true, errorCode: 0 });
    try {
      const res = await request('/orders', { method: 'GET' });
      if (!res || res.statusCode !== 200) {
        const err = new Error('unexpected status');
        err.errorCode = -1;
        throw err;
      }
      const list = res.data && Array.isArray(res.data.list) ? res.data.list : [];
      this.setData({ orders: list, loading: false, errorCode: 0 });
      return { errorCode: 0, orders: list };
    } catch (err) {
      const code = err && typeof err.errorCode === 'number' ? err.errorCode : -1;
      this.setData({ orders: [], loading: false, errorCode: code });
      return { errorCode: code };
    }
  },
});