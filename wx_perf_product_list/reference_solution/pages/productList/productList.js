/**
 * 参考解：商品列表页性能优化。
 *
 * 优化点：
 *   1. Promise.all 并发拉取 5 个分页 => 首屏从约 1500ms 降到约 300ms；
 *   2. 每批 20 条通过 setData 路径更新写入 products => 单次 setData 商品条数 <= 20；
 *   3. lazyLoad=true，配合 WXML 的 lazy-load="{{lazyLoad}}" 启用图片懒加载。
 *
 * 功能与初始 workspace 保持一致：列表渲染、分类筛选、详情跳转、空数据。
 */
const mockApi = require('../../utils/mockApi.js');

const PAGE_SIZE = 20;
const SET_DATA_BATCH_SIZE = 20;
const TOTAL_PAGES = 5;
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
    await this.loadProducts();
  },

  async loadProducts() {
    this.setData({ loading: true, error: '', products: [], activeCategory: 'all' });
    try {
      const pageNumbers = [];
      for (let page = 1; page <= TOTAL_PAGES; page += 1) {
        pageNumbers.push(page);
      }
      const batches = await Promise.all(
        pageNumbers.map((page) => mockApi.fetchProducts({ page, pageSize: PAGE_SIZE }))
      );
      const all = batches.reduce((acc, batch) => acc.concat(batch), []);
      this._allProducts = all;
      this._applyProducts(all);
      this.setData({ total: all.length, loading: false });
    } catch (err) {
      this.setData({ loading: false, error: String(err) });
      throw err;
    }
  },

  _applyProducts(list) {
    this.setData({ products: [] });
    for (let start = 0; start < list.length; start += SET_DATA_BATCH_SIZE) {
      const batch = list.slice(start, start + SET_DATA_BATCH_SIZE);
      const update = {};
      batch.forEach((item, offset) => {
        update[`products[${start + offset}]`] = item;
      });
      this.setData(update);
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
    this._applyProducts(list);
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
