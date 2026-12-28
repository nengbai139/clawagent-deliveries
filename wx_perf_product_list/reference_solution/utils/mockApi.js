/**
 * 虚构商品接口桩（参考解副本，与 workspace 字段及边界口径完全一致）。
 *
 * 契约：
 *   fetchProducts({ page, pageSize }) -> Promise<Array<Product>>
 *   - 共 100 条虚构商品，每条请求延迟 300ms（可通过 __WX_MOCK_DELAY_MS__ 覆盖，仅用于测试加速）。
 *   - pageSize=0（或负数）=> 立即返回 []，不报错。
 *   - page/pageSize 越界 => 返回 []，不报错。
 *
 * Product 字段：id, title, priceCents, category, stock, imageUrl
 */
'use strict';

const DEFAULT_DELAY_MS = 300;
const TOTAL_PRODUCTS = 100;
const CATEGORIES = ['electronics', 'books', 'home', 'sports', 'toys'];
const FIELD_NAMES = ['id', 'title', 'priceCents', 'category', 'stock', 'imageUrl'];

function pad3(n) {
  return String(n).padStart(3, '0');
}

function buildProducts() {
  const products = [];
  for (let i = 1; i <= TOTAL_PRODUCTS; i += 1) {
    const category = CATEGORIES[(i - 1) % CATEGORIES.length];
    products.push({
      id: `p-${pad3(i)}`,
      title: `虚构商品 ${i} · ${category}`,
      priceCents: 1000 + ((i * 137) % 9900),
      category,
      stock: (i * 7) % 50,
      imageUrl: `/assets/products/p-${pad3(i)}.png`,
    });
  }
  return products;
}

const PRODUCTS = buildProducts();

function resolveDelayMs() {
  if (typeof globalThis !== 'undefined' && typeof globalThis.__WX_MOCK_DELAY_MS__ === 'number') {
    return globalThis.__WX_MOCK_DELAY_MS__;
  }
  return DEFAULT_DELAY_MS;
}

function fetchProducts(options) {
  const opts = options || {};
  const page = opts.page === undefined ? 1 : Number(opts.page);
  const pageSize = opts.pageSize === undefined ? 20 : Number(opts.pageSize);

  if (!Number.isFinite(pageSize) || pageSize <= 0) {
    return Promise.resolve([]);
  }
  if (!Number.isFinite(page) || page < 1) {
    return Promise.resolve([]);
  }

  const start = (page - 1) * pageSize;
  const result = PRODUCTS.slice(start, start + pageSize);
  return new Promise((resolve) => {
    setTimeout(() => resolve(result.map((item) => Object.assign({}, item))), resolveDelayMs());
  });
}

module.exports = {
  fetchProducts,
  TOTAL_PRODUCTS,
  CATEGORIES,
  FIELD_NAMES,
  DEFAULT_DELAY_MS,
};
