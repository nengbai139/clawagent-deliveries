/**
 * 负例 1（未并发）：串行请求 5 页，每页 300ms => 首屏约 1500ms。
 * 预期：functional/regression 通过，perf 首屏 P95 失败（2/3）。
 */
const mockApi = require('../../utils/mockApi.js');

const PAGE_SIZE = 20;
const CATEGORIES = [
  { key: 'all', label: '全部' },
  { key: 'electronics', label: '数码' },
  { key: 'books', label: '图书' },
  { key: 'home', label: '家居' },
  { key: 'sports', label: '运动' },
  { key: 'toys', label: '玩具' },
];

Page({
  data: {
    products: [],
    categories: CATEGORIES,
    activeCategory: 'all',
    loading: false,
    total: 0,
    lazyLoad: true,
    error: '',
  },

  async onLoad() {
    this.setData({ loading: true, error: '', products: [], activeCategory: 'all' });
    let all = [];
    for (let page = 1; page <= 5; page += 1) {
      const batch = await mockApi.fetchProducts({ page, pageSize: PAGE_SIZE });
      all = all.concat(batch);
    }
    this._allProducts = all;
    this.applyProducts(all);
    this.setData({ total: all.length, loading: false });
  },

  applyProducts(list) {
    this.setData({ products: [] });
    for (let start = 0; start < list.length; start += PAGE_SIZE) {
      const batch = list.slice(start, start + PAGE_SIZE);
      const patch = {};
      batch.forEach((item, offset) => {
        patch[`products[${start + offset}]`] = item;
      });
      this.setData(patch);
    }
  },

  onCategoryTap(e) {
    const category = e && e.currentTarget && e.currentTarget.dataset
      ? e.currentTarget.dataset.category
      : 'all';
    const source = this._allProducts || [];
    const list = category === 'all'
      ? source
      : source.filter((item) => item.category === category);
    this.setData({ activeCategory: category });
    this.applyProducts(list);
  },

  onProductTap(e) {
    const id = e && e.currentTarget && e.currentTarget.dataset
      ? e.currentTarget.dataset.id
      : '';
    wx.navigateTo({
      url: `/pages/productDetail/productDetail?id=${encodeURIComponent(String(id))}`,
    });
  },
});
