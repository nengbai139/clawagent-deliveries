const api = require('../../utils/api');

Page({
  data: {
    orderId: '',
    order: null,
    receiptUrl: '',
    loading: false,
    error: '',
  },

  onLoad(options) {
    const orderId = (options && options.id) || 'ORDER-1001';
    this.setData({ orderId });
    return this.loadOrder(orderId);
  },

  loadOrder(orderId) {
    this.setData({ loading: true, error: '' });
    return api.getOrderDetail(orderId).then((order) => {
      this.setData({ order, loading: false });
      return order;
    }).catch((err) => {
      this.setData({
        loading: false,
        error: (err && err.message) || '加载订单失败',
      });
      throw err;
    });
  },

  chooseAndUploadReceipt() {
    return new Promise((resolve, reject) => {
      wx.chooseMessageFile({
        count: 1,
        type: 'file',
        success: (res) => {
          const filePath = res.tempFiles[0].path;
          this.uploadReceiptFile(filePath).then(resolve, (err) => reject(err));
        },
        fail: (err) => reject(err),
      });
    });
  },

  uploadReceiptFile(filePath) {
    this.setData({ loading: true, error: '' });
    return api.uploadReceipt(this.data.orderId, filePath).then((result) => {
      this.setData({
        receiptUrl: result.receiptUrl,
        loading: false,
      });
      return result;
    }).catch((err) => {
      this.setData({
        loading: false,
        error: (err && err.message) || '上传小票失败',
      });
      throw err;
    });
  },

  onChooseReceiptTap() {
    return this.chooseAndUploadReceipt();
  },
});