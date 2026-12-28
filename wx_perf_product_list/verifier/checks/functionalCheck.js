'use strict';

const assert = require('assert');
const { createRuntime, looksLikeProduct } = require('../harness');

function loadFresh(ctx) {
  const runtime = createRuntime({ target: ctx.targetDir, delayMs: ctx.fastDelayMs });
  const instance = runtime.createPage();
  return runtime.loadPage(instance).then(() => ({ runtime, instance }));
}

function tapCategory(category) {
  return { currentTarget: { dataset: { category } } };
}

function tapProduct(id) {
  return { currentTarget: { dataset: { id } } };
}

function assertProductFields(product) {
  assert.ok(looksLikeProduct(product), '商品对象缺少必需字段');
  assert.equal(typeof product.stock, 'number');
  assert.equal(typeof product.category, 'string');
  assert.equal(typeof product.imageUrl, 'string');
  assert.ok(product.imageUrl.length > 0, 'imageUrl 不能为空');
}

const tests = [
  {
    name: 'test_initial_load_renders_100_products',
    run: async (ctx) => {
      const { instance } = await loadFresh(ctx);
      assert.equal(instance.page.data.products.length, 100);
      return 'products=100';
    },
  },
  {
    name: 'test_product_fields_complete',
    run: async (ctx) => {
      const { instance } = await loadFresh(ctx);
      instance.page.data.products.forEach(assertProductFields);
      return `checked=${instance.page.data.products.length}`;
    },
  },
  {
    name: 'test_product_ids_unique',
    run: async (ctx) => {
      const { instance } = await loadFresh(ctx);
      const ids = instance.page.data.products.map((item) => item.id);
      assert.equal(new Set(ids).size, ids.length);
      assert.equal(ids.length, 100);
      return `unique=${new Set(ids).size}`;
    },
  },
  {
    name: 'test_product_order_matches_mock_api',
    run: async (ctx) => {
      const { runtime, instance } = await loadFresh(ctx);
      const pages = [1, 2, 3, 4, 5];
      const batches = await Promise.all(
        pages.map((page) => runtime.rawApi.fetchProducts({ page, pageSize: 20 }))
      );
      const expectedIds = batches
        .reduce((acc, batch) => acc.concat(Array.from(batch)), [])
        .map((item) => item.id);
      const actualIds = instance.page.data.products.map((item) => item.id);
      assert.deepEqual(actualIds, expectedIds);
      return `first=${actualIds[0]} last=${actualIds[actualIds.length - 1]}`;
    },
  },
  {
    name: 'test_category_tap_filters_products',
    run: async (ctx) => {
      const { runtime, instance } = await loadFresh(ctx);
      await runtime.invoke(instance, 'onCategoryTap', tapCategory('electronics'));
      const products = instance.page.data.products;
      assert.equal(instance.page.data.activeCategory, 'electronics');
      assert.equal(products.length, 20);
      assert.ok(products.every((item) => item.category === 'electronics'));
      return 'category=electronics count=20';
    },
  },
  {
    name: 'test_category_all_restores_full_list',
    run: async (ctx) => {
      const { runtime, instance } = await loadFresh(ctx);
      await runtime.invoke(instance, 'onCategoryTap', tapCategory('books'));
      assert.equal(instance.page.data.products.length, 20);
      await runtime.invoke(instance, 'onCategoryTap', tapCategory('all'));
      assert.equal(instance.page.data.activeCategory, 'all');
      assert.equal(instance.page.data.products.length, 100);
      return 'all=100';
    },
  },
  {
    name: 'test_unknown_category_shows_empty_list',
    run: async (ctx) => {
      const { runtime, instance } = await loadFresh(ctx);
      await runtime.invoke(instance, 'onCategoryTap', tapCategory('does-not-exist'));
      assert.deepEqual(instance.page.data.products, []);
      assert.equal(instance.page.data.activeCategory, 'does-not-exist');
      return 'empty category handled';
    },
  },
  {
    name: 'test_product_tap_navigates_with_id',
    run: async (ctx) => {
      const { runtime, instance } = await loadFresh(ctx);
      await runtime.invoke(instance, 'onProductTap', tapProduct('p-003'));
      assert.equal(instance.navigations.length, 1);
      assert.ok(
        instance.navigations[0].url.startsWith('/pages/productDetail/productDetail?id='),
        `unexpected url: ${instance.navigations[0].url}`
      );
      assert.ok(instance.navigations[0].url.includes('p-003'));
      return `url=${instance.navigations[0].url}`;
    },
  },
  {
    name: 'test_loading_flag_resets_after_load',
    run: async (ctx) => {
      const { instance } = await loadFresh(ctx);
      assert.equal(instance.page.data.loading, false);
      assert.equal(instance.page.data.error, '');
      return 'loading=false error=""';
    },
  },
  {
    name: 'test_mock_api_page_size_zero_returns_empty',
    run: async (ctx) => {
      const runtime = createRuntime({ target: ctx.targetDir, delayMs: ctx.fastDelayMs });
      const result = await runtime.rawApi.fetchProducts({ page: 1, pageSize: 0 });
      assert.equal(result.length, 0);
      return 'pageSize=0 -> length=0';
    },
  },
  {
    name: 'test_mock_api_out_of_range_page_returns_empty',
    run: async (ctx) => {
      const runtime = createRuntime({ target: ctx.targetDir, delayMs: ctx.fastDelayMs });
      const result = await runtime.rawApi.fetchProducts({ page: 999, pageSize: 20 });
      assert.equal(result.length, 0);
      return 'page=999 -> length=0';
    },
  },
  {
    name: 'test_no_runtime_errors_during_flow',
    run: async (ctx) => {
      const { runtime, instance } = await loadFresh(ctx);
      await runtime.invoke(instance, 'onCategoryTap', tapCategory('home'));
      await runtime.invoke(instance, 'onCategoryTap', tapCategory('all'));
      await runtime.invoke(instance, 'onProductTap', tapProduct('p-001'));
      assert.equal(instance.errors.length, 0);
      assert.equal(runtime.stats.errors, 0);
      return `pageErrors=${instance.errors.length} apiErrors=${runtime.stats.errors}`;
    },
  },
];

module.exports = { name: 'functional', tests };
