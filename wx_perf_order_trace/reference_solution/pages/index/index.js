const { generateOrders } = require('../../data/seed.js');
const api = require('../../utils/api.js');

const PAGE_SIZE = 20;
const MAX_FETCH_ATTEMPTS = 3;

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

async function fetchWithRetry(order) {
  let lastError = null;
  for (let attempt = 0; attempt < MAX_FETCH_ATTEMPTS; attempt++) {
    try {
      return await api.fetchOrder(order);
    } catch (err) {
      lastError = err;
    }
  }
  throw lastError;
}

Page({
  data: {
    title: '订单列表',
    loading: false,
    total: 0,
    orders: [],
  },

  async onLoad() {
    this.setData({ title: '订单列表', loading: true, orders: [], total: 0 });
    const raw = generateOrders(500);
    const results = await Promise.all(raw.map((order) => fetchWithRetry(order)));
    this._allOrders = results.map(decorate);
    this.setData({
      orders: this._allOrders.slice(0, PAGE_SIZE),
      total: this._allOrders.length,
      loading: false,
    });
  },

  onScrollToLower() {
    if (!this._allOrders) {
      return;
    }
    const current = this.data.orders.length;
    if (current >= this._allOrders.length) {
      return;
    }
    const nextBatch = this._allOrders.slice(current, current + PAGE_SIZE);
    this.setData({ orders: this.data.orders.concat(nextBatch) });
  },

  onOrderTap(event) {
    const orderId = event.currentTarget.dataset.id;
    wx.navigateTo({ url: '/pages/list/list?order_id=' + orderId });
  },
});
