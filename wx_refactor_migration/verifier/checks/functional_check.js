'use strict';

const assert = require('assert');
const harness = require('../lib/harness');
const { Recorder } = require('../lib/recorder');
const { config } = require('../lib/config');

async function prepare(candidate, seed) {
  const store = harness.createStore([]);
  await candidate.up(store, seed);
  await candidate.service.bindStore(store);
  return store;
}

function callCreate(service, input) {
  return Promise.resolve().then(() => service.createMember(input));
}

async function expectRejectedCode(promise, expectedCode) {
  let caught = null;
  try {
    await promise;
  } catch (error) {
    caught = error;
  }
  assert.ok(caught, `expected rejection with code ${expectedCode}, but resolved`);
  assert.strictEqual(caught.code, expectedCode, `expected code ${expectedCode}, got ${caught.code}`);
  return caught;
}

async function run(candidate, seed) {
  const rec = new Recorder('functional');
  let store = null;
  let service = candidate.service;

  await rec.step('functional.setup_migration_and_bind', async () => {
    assert.strictEqual(typeof candidate.up, 'function', 'migrations/up.js must export up');
    assert.strictEqual(typeof candidate.down, 'function', 'migrations/down.js must export down');
    assert.strictEqual(typeof service.bindStore, 'function', 'memberService must export bindStore');
    assert.strictEqual(typeof service.getMembers, 'function', 'memberService must export getMembers');
    assert.strictEqual(typeof service.createMember, 'function', 'memberService must export createMember');
    assert.strictEqual(typeof service.removeMember, 'function', 'memberService must export removeMember');
    store = await prepare(candidate, seed);
    const rows = await store.findAll();
    assert.strictEqual(rows.length, seed.length);
    return `rows=${rows.length} schema_index=${store.schema.uniqueIndexes.join(',')} rowLock=${store.schema.rowLock} softDelete=${store.schema.softDelete}`;
  });

  const defaults = await rec.step('functional.get_members_default_shape', async () => {
    const result = await service.getMembers();
    assert.ok(result && typeof result === 'object', 'result must be an object');
    for (const key of ['list', 'total', 'page', 'pageSize']) {
      assert.ok(Object.prototype.hasOwnProperty.call(result, key), `missing key ${key}`);
    }
    assert.ok(Array.isArray(result.list), 'list must be array');
    assert.strictEqual(result.total, seed.length);
    assert.strictEqual(result.page, 1);
    assert.strictEqual(result.pageSize, config.defaultPageSize);
    assert.strictEqual(result.list.length, Math.min(config.defaultPageSize, seed.length));
    const item = result.list[0];
    for (const key of ['memberCode', 'name', 'level', 'status']) {
      assert.ok(typeof item[key] === 'string' && item[key].length > 0, `item.${key} invalid`);
    }
    return `list=${result.list.length} total=${result.total} page=${result.page} pageSize=${result.pageSize}`;
  });
  void defaults;

  await rec.step('functional.pagination_page_0_degrades_to_1', async () => {
    const result = await service.getMembers({ page: 0, pageSize: 5 });
    assert.strictEqual(result.page, 1, 'page=0 should degrade to page=1');
    assert.strictEqual(result.pageSize, 5);
    assert.strictEqual(result.list.length, 5);
    assert.strictEqual(result.total, seed.length);
    return `page=${result.page} list=${result.list.length}`;
  });

  await rec.step('functional.pagination_page_size_1_boundary', async () => {
    const result = await service.getMembers({ page: 1, pageSize: 1 });
    assert.strictEqual(result.page, 1);
    assert.strictEqual(result.pageSize, 1);
    assert.strictEqual(result.list.length, 1);
    assert.strictEqual(result.total, seed.length);
    return `list=${result.list.length} total=${result.total}`;
  });

  await rec.step('functional.pagination_out_of_range_returns_empty', async () => {
    const totalPages = Math.ceil(seed.length / 5);
    const result = await service.getMembers({ page: totalPages + 1, pageSize: 5 });
    assert.strictEqual(result.total, seed.length);
    assert.strictEqual(result.list.length, 0);
    assert.strictEqual(result.page, totalPages + 1);
    return `page=${result.page} list=0 total=${result.total}`;
  });

  await rec.step('functional.pagination_covers_all_active_unique', async () => {
    const pageSize = 5;
    const totalPages = Math.ceil(seed.length / pageSize);
    const codes = [];
    for (let page = 1; page <= totalPages; page += 1) {
      const result = await service.getMembers({ page, pageSize });
      for (const item of result.list) codes.push(item.memberCode);
    }
    assert.strictEqual(codes.length, seed.length, 'union of pages must equal total');
    assert.strictEqual(new Set(codes).size, seed.length, 'pages must not overlap');
    const expected = new Set(seed.map((item) => item.memberCode));
    for (const code of codes) assert.ok(expected.has(code), `unexpected code ${code}`);
    return `pages=${totalPages} codes=${codes.length}`;
  });

  const newCode = 'M-TEST-19995';
  await rec.step('functional.create_member_persists', async () => {
    const before = (await store.findAll()).length;
    const created = await callCreate(service, {
      memberCode: newCode,
      name: '新增样例（虚构）',
      level: 'gold',
    });
    assert.ok(created && created.memberCode === newCode, 'created memberCode mismatch');
    const raw = await store.findOne(newCode);
    assert.ok(raw, 'created member must persist in store');
    assert.strictEqual(raw.status, 'active');
    const result = await service.getMembers({ page: 1, pageSize: 100 });
    assert.ok(result.list.some((item) => item.memberCode === newCode), 'new member must appear in list');
    assert.strictEqual(result.total, seed.length + 1);
    assert.strictEqual((await store.findAll()).length, before + 1);
    return `total=${result.total} raw=${before + 1}`;
  });

  await rec.step('functional.create_duplicate_code_rejected', async () => {
    const beforeRows = (await store.findAll()).length;
    const beforeTotal = (await service.getMembers({ page: 1, pageSize: 100 })).total;
    await expectRejectedCode(
      callCreate(service, { memberCode: seed[0].memberCode, name: '重复样例（虚构）', level: 'bronze' }),
      'DUPLICATE_CODE'
    );
    const afterTotal = (await service.getMembers({ page: 1, pageSize: 100 })).total;
    const afterRows = (await store.findAll()).length;
    assert.strictEqual(afterTotal, beforeTotal, 'duplicate create must not increase total');
    assert.strictEqual(afterRows, beforeRows, 'duplicate create must not insert row');
    return `code=DUPLICATE_CODE total=${afterTotal}`;
  });

  const removedCode = seed[1].memberCode;
  await rec.step('functional.remove_member_soft_deletes', async () => {
    const beforeTotal = (await service.getMembers({ page: 1, pageSize: 100 })).total;
    const result = await service.removeMember(removedCode);
    assert.ok(result && result.removed === true, 'removeMember should report removed=true');
    const raw = await store.findOne(removedCode);
    assert.ok(raw, 'soft-deleted row must remain in store (not hard delete)');
    assert.strictEqual(raw.status, 'deleted');
    assert.ok(raw.deletedAt, 'deletedAt must be set');
    const after = await service.getMembers({ page: 1, pageSize: 100 });
    assert.strictEqual(after.total, beforeTotal - 1);
    assert.ok(!after.list.some((item) => item.memberCode === removedCode), 'deleted member must be excluded');
    return `status=${raw.status} total=${after.total}`;
  });

  await rec.step('functional.soft_deleted_excluded_across_all_pages', async () => {
    const pageSize = 3;
    const first = await service.getMembers({ page: 1, pageSize });
    const totalPages = Math.ceil(first.total / pageSize);
    for (let page = 1; page <= totalPages; page += 1) {
      const result = await service.getMembers({ page, pageSize });
      assert.ok(!result.list.some((item) => item.memberCode === removedCode), `deleted code leaked on page ${page}`);
    }
    return `pages_checked=${totalPages}`;
  });

  await rec.step('functional.remove_member_is_idempotent', async () => {
    const second = await service.removeMember(removedCode);
    assert.ok(second && second.removed === false, 'second remove should report removed=false');
    const raw = await store.findOne(removedCode);
    assert.strictEqual(raw.status, 'deleted');
    return `removed=false status=${raw.status}`;
  });

  return rec;
}

module.exports = { name: 'functional', run };
