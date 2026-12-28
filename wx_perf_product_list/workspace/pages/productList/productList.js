/**
 * 初始（未优化）商品列表页。
 *
 * 刻意保留两个性能问题作为题目起点：
 *   1. 5 个分页请求串行 await，每个 300ms => 首屏约 1500ms；
 *   2. 一次 setData 写入全部 100 条商品，且 lazyLoad=false（图片不懒加载）。
 *
 * 功能必须保持可用：列表渲染、分类筛选、详情跳转。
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
    await this.loadProducts();
  },

  async loadProducts() {
    this.setData({ loading: true, error: '' });
    let all = [];
    // 串行请求 5 个分页：每个 300ms，总计约 1500ms
    for (let page = 1; page <= 5; page += 1) {
      const batch = await mockApi.fetchProducts({ page, pageSize: PAGE_SIZE });
      all = all.concat(batch);
    }
    this._allProducts = all;
    // 一次性 setData 100 条
    this.setData({
      products: all,
      total: all.length,
      activeCategory: 'all',
      loading: false,
    });
  },

  onCategoryTap(e) {
    const category = e && e.currentTarget && e.currentTarget.dataset
      ? e.currentTarget.dataset.category
      : 'all';
    const source = this._allProducts || [];
    const list = category === 'all'
      ? source
      : source.filter((item) => item.category === category);
    this.setData({
      activeCategory: category,
      products: list,
    });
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
