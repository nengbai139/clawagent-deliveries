'use strict';

const assert = require('assert');
const fs = require('fs');
const path = require('path');
const harness = require('../lib/harness');
const { Recorder } = require('../lib/recorder');

async function run(candidate, seed) {
  const rec = new Recorder('regression');
  let store = null;

  await rec.step('regression.setup_migration_and_bind', async () => {
    store = harness.createStore([]);
    await candidate.up(store, seed);
    await candidate.service.bindStore(store);
    return `rows=${(await store.findAll()).length}`;
  });

  await rec.step('regression.page_source_no_legacy_api_coupling', async () => {
    const pageJs = path.join(candidate.root, candidate.pageFile);
    assert.ok(fs.existsSync(pageJs), 'page js file missing');
    const source = fs.readFileSync(pageJs, 'utf8');
    assert.ok(!/legacy\/utils\/api/.test(source), 'page must not require legacy/utils/api');
    assert.ok(!/legacy/.test(source), 'page source should not reference legacy module');
    assert.ok(/memberService/.test(source), 'page must call memberService');
    return 'legacy_imports=0';
  });

  await rec.step('regression.service_pagination_not_legacy_full_list', async () => {
    const result = await candidate.service.getMembers({ page: 1, pageSize: 3 });
    assert.strictEqual(result.list.length, 3);
    assert.ok(result.list.length < result.total, 'pagination must return subset, not legacy full list');
    assert.strictEqual(result.total, seed.length);
    return `list=${result.list.length} total=${result.total}`;
  });

  const page = await rec.step('regression.page_onload_uses_paginated_service', async () => {
    assert.ok(candidate.pageDef, 'Page({...}) definition missing');
    const instance = harness.instantiatePage(candidate.pageDef, candidate.wxStub);
    assert.strictEqual(typeof instance.onLoad, 'function', 'page.onLoad missing');
    await instance.onLoad({ pageSize: 5 });
    assert.strictEqual(instance.data.list.length, 5);
    assert.strictEqual(instance.data.total, seed.length);
    assert.strictEqual(instance.data.page, 1);
    assert.strictEqual(instance.data.pageSize, 5);
    return instance;
  });
  void page;

  await rec.step('regression.page_next_prev_reach_bottom_interaction', async () => {
    const instance = harness.instantiatePage(candidate.pageDef, candidate.wxStub);
    await instance.onLoad({ pageSize: 5 });
    const page1Codes = instance.data.list.map((item) => item.memberCode);
    assert.strictEqual(page1Codes.length, 5);

    assert.strictEqual(typeof instance.nextPage, 'function', 'page.nextPage missing');
    await instance.nextPage();
    assert.strictEqual(instance.data.page, 2);
    assert.strictEqual(instance.data.list.length, 5);
    const page2Codes = instance.data.list.map((item) => item.memberCode);
    assert.ok(page2Codes.every((code) => !page1Codes.includes(code)), 'page 2 must not overlap page 1');

    assert.strictEqual(typeof instance.onReachBottom, 'function', 'page.onReachBottom missing');
    await instance.onReachBottom();
    assert.strictEqual(instance.data.page, 3);
    assert.strictEqual(instance.data.list.length, 2);
    assert.strictEqual(instance.data.total, seed.length);

    assert.strictEqual(typeof instance.prevPage, 'function', 'page.prevPage missing');
    await instance.prevPage();
    assert.strictEqual(instance.data.page, 2);
    assert.strictEqual(instance.data.list.length, 5);
    return `page=${instance.data.page} list=${instance.data.list.length} total=${instance.data.total}`;
  });

  await rec.step('regression.page_pull_down_refresh_and_remove_interaction', async () => {
    const instance = harness.instantiatePage(candidate.pageDef, candidate.wxStub);
    await instance.onLoad({ pageSize: 5 });
    const target = seed[2].memberCode;
    assert.strictEqual(typeof instance.onRemove, 'function', 'page.onRemove missing');
    const result = await instance.onRemove({ detail: { memberCode: target } });
    assert.ok(result && result.removed === true, 'page.onRemove should soft-delete target');
    assert.strictEqual(instance.data.total, seed.length - 1);
    assert.ok(!instance.data.list.some((item) => item.memberCode === target), 'removed item must disappear');
    const beforeStops = candidate.wxStub.calls.stopPullDownRefresh;
    if (typeof instance.onPullDownRefresh === 'function') {
      await instance.onPullDownRefresh();
    }
    assert.strictEqual(instance.data.page, 1);
    assert.ok(candidate.wxStub.calls.stopPullDownRefresh >= beforeStops);
    return `total=${instance.data.total} page=${instance.data.page}`;
  });

  await rec.step('regression.no_network_requests', async () => {
    assert.strictEqual(candidate.wxStub.calls.requests.length, 0, 'verifier runtime must not call wx.request');
    return `requests=${candidate.wxStub.calls.requests.length}`;
  });

  return rec;
}

module.exports = { name: 'regression', run };
