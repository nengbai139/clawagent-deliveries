/**
 * 负例 3（未懒加载）：并发 + 分批 setData，但 lazyLoad=false。
 * 预期：functional/regression 通过，perf 滚动帧率失败（2/3）。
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
    lazyLoad: false,
    error: '',
  },

  async onLoad() {
    this.setData({ loading: true, error: '', products: [], activeCategory: 'all' });
    const requests = [];
    for (let page = 1; page <= 5; page += 1) {
      requests.push(mockApi.fetchProducts({ page, pageSize: PAGE_SIZE }));
    }
    const pages = await Promise.all(requests);
    const all = pages.reduce((acc, items) => acc.concat(items), []);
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
