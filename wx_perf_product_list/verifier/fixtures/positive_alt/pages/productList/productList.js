/**
 * 正例 2（不同正确实现）：并发请求；用回调串行写批（与参考解的 for 循环写法不同）。
 * 预期：functional 12/12、regression 8/8、perf 3/3，退出码 0。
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

  onLoad() {
    return this.reloadList();
  },

  async reloadList() {
    this.setData({ loading: true, error: '', products: [], total: 0, activeCategory: 'all' });
    const pending = [];
    for (let page = 1; page <= 5; page += 1) {
      pending.push(mockApi.fetchProducts({ page, pageSize: PAGE_SIZE }));
    }
    const pages = await Promise.all(pending);
    const merged = pages.reduce((acc, items) => acc.concat(items), []);
    this._source = merged;
    await this.paintInChunks(merged);
    this.setData({ total: merged.length, loading: false });
  },

  paintInChunks(list) {
    this.setData({ products: [] });
    let cursor = 0;
    const next = () => {
      if (cursor >= list.length) return Promise.resolve();
      const part = list.slice(cursor, cursor + PAGE_SIZE);
      const patch = {};
      part.forEach((item, index) => {
        patch[`products[${cursor + index}]`] = item;
      });
      cursor += part.length;
      return new Promise((resolve) => {
        this.setData(patch, () => resolve());
      }).then(next);
    };
    return next();
  },

  onCategoryTap(e) {
    const category = e && e.currentTarget && e.currentTarget.dataset
      ? e.currentTarget.dataset.category
      : 'all';
    const source = this._source || [];
    const list = category === 'all'
      ? source
      : source.filter((item) => item.category === category);
    this.setData({ activeCategory: category });
    return this.paintInChunks(list);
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
