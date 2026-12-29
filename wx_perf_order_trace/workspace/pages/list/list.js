const { generateOrders } = require('../../data/seed.js');
const api = require('../../utils/api.js');

function formatPrice(cents) {
  return '¥' + (cents / 100).toFixed(2);
}

Page({
  data: {
    orderId: '',
    skuId: '',
    priceText: '',
    createdAt: '',
    found: false,
    loading: false,
  },

  async onLoad(options) {
    const orderId = options && options.order_id ? String(options.order_id) : '';
    const raw = generateOrders(500).find((o) => o.order_id === orderId);
    if (!raw) {
      this.setData({ orderId, found: false, loading: false });
      return;
    }
    this.setData({ orderId, loading: true });
    try {
      const order = await api.fetchOrder(raw);
      this.setData({
        skuId: order.sku_id,
        priceText: formatPrice(order.price_cents),
        createdAt: order.created_at,
        found: true,
        loading: false,
      });
    } catch (err) {
      this.setData({ found: false, loading: false });
    }
  },
});
