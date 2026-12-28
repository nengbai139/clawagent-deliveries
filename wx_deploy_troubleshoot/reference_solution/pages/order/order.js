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
    return request('/orders', { method: 'GET' })
      .then((res) => {
        const statusCode = res && Number.isInteger(res.statusCode) ? res.statusCode : 200;
        if (statusCode < 200 || statusCode >= 300) {
          const error = new Error(`http ${statusCode}`);
          error.errorCode = -1;
          throw error;
        }
        const list = res && res.data && Array.isArray(res.data.list) ? res.data.list : [];
        this.setData({ orders: list, loading: false, errorCode: 0 });
        return res;
      })
      .catch((err) => {
        const errorCode = err && typeof err.errorCode === 'number' ? err.errorCode : -1;
        this.setData({ orders: [], loading: false, errorCode });
        return { errorCode };
      });
  },
});