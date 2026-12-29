const { generateOrders } = require('../../data/seed.js');
const api = require('../../utils/api.js');

function formatPrice(cents) {
  return '¥' + (cents / 100).toFixed(2);
}

function decorate(order) {
  return {
    order_id: order.order_id,
    sku_id: order.sku_id,
    price_cents: order.price_cents,
    created_at: order.created_at,
    priceText: formatPrice(order.price_cents),
  };
}

Page({
  data: {
    title: '订单列表',
    loading: false,
    total: 0,
    orders: [],
  },

  async onLoad() {
    this.setData({ title: '订单列表' });
    this.setData({ loading: true });
    const raw = generateOrders(500);
    this.setData({ total: raw.length });
    const loaded = [];
    for (let i = 0; i < raw.length; i++) {
      const order = await api.fetchOrder(raw[i]);
      loaded.push(decorate(order));
    }
    this.setData({ orders: loaded });
    this.setData({ loading: false });
  },

  onOrderTap(event) {
    const orderId = event.currentTarget.dataset.id;
    wx.navigateTo({ url: '/pages/list/list?order_id=' + orderId });
  },

  onScrollToLower() {
    // Not implemented in the initial workspace.
  },
});
