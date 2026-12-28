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

const tests = [
  {
    name: 'test_list_loads_after_on_load',
    run: async (ctx) => {
      const { instance } = await loadFresh(ctx);
      assert.equal(instance.page.data.loading, false);
      assert.equal(instance.page.data.products.length, 100);
      assert.equal(instance.page.data.total, 100);
      return 'products=100 total=100';
    },
  },
  {
    name: 'test_category_filter_preserves_active_category',
    run: async (ctx) => {
      const { runtime, instance } = await loadFresh(ctx);
      await runtime.invoke(instance, 'onCategoryTap', tapCategory('books'));
      assert.equal(instance.page.data.activeCategory, 'books');
      assert.ok(instance.page.data.products.every((item) => item.category === 'books'));
      return 'activeCategory=books';
    },
  },
  {
    name: 'test_category_filter_does_not_mutate_source_list',
    run: async (ctx) => {
      const { runtime, instance } = await loadFresh(ctx);
      const originalIds = instance.page.data.products.map((item) => item.id);
      await runtime.invoke(instance, 'onCategoryTap', tapCategory('electronics'));
      await runtime.invoke(instance, 'onCategoryTap', tapCategory('home'));
      await runtime.invoke(instance, 'onCategoryTap', tapCategory('all'));
      const restoredIds = instance.page.data.products.map((item) => item.id);
      assert.deepEqual(restoredIds, originalIds);
      return 'restored=100 sameOrder=true';
    },
  },
  {
    name: 'test_product_tap_with_string_id_passes_id_through',
    run: async (ctx) => {
      const { runtime, instance } = await loadFresh(ctx);
      await runtime.invoke(instance, 'onProductTap', tapProduct('p-042'));
      assert.equal(instance.navigations.length, 1);
      assert.ok(instance.navigations[0].url.endsWith('id=p-042'));
      return 'id=p-042';
    },
  },
  {
    name: 'test_empty_page_does_not_throw',
    run: async (ctx) => {
      const runtime = createRuntime({ target: ctx.targetDir, delayMs: ctx.fastDelayMs });
      const page = await runtime.rawApi.fetchProducts({ page: 99, pageSize: 20 });
      assert.equal(page.length, 0);
      return 'empty page handled';
    },
  },
  {
    name: 'test_page_size_zero_is_noop_no_throw',
    run: async (ctx) => {
      const runtime = createRuntime({ target: ctx.targetDir, delayMs: ctx.fastDelayMs });
      const result = await runtime.rawApi.fetchProducts({ page: 1, pageSize: 0 });
      assert.equal(result.length, 0);
      return 'pageSize=0 noop';
    },
  },
  {
    name: 'test_fields_stable_across_category_filter',
    run: async (ctx) => {
      const { runtime, instance } = await loadFresh(ctx);
      await runtime.invoke(instance, 'onCategoryTap', tapCategory('sports'));
      const products = instance.page.data.products;
      assert.equal(products.length, 20);
      products.forEach((item) => {
        assert.ok(looksLikeProduct(item));
        assert.equal(item.category, 'sports');
        assert.equal(typeof item.stock, 'number');
        assert.equal(typeof item.imageUrl, 'string');
      });
      return 'sports fields=20';
    },
  },
  {
    name: 'test_render_state_stable_across_reload',
    run: async (ctx) => {
      const first = await loadFresh(ctx);
      const firstIds = first.instance.page.data.products.map((item) => item.id);
      const runtime = createRuntime({ target: ctx.targetDir, delayMs: ctx.fastDelayMs });
      const secondInstance = runtime.createPage();
      await runtime.loadPage(secondInstance);
      const secondIds = secondInstance.page.data.products.map((item) => item.id);
      assert.deepEqual(secondIds, firstIds);
      assert.equal(first.instance.errors.length, 0);
      assert.equal(secondInstance.errors.length, 0);
      return `twoRunsSameIds=${secondIds.length}`;
    },
  },
];

module.exports = { name: 'regression', tests };
