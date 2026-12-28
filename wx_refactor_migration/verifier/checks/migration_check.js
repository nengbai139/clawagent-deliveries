'use strict';

const assert = require('assert');
const harness = require('../lib/harness');
const { Recorder } = require('../lib/recorder');

async function expectStoreReject(promise, expectedCode) {
  let caught = null;
  try {
    await promise;
  } catch (error) {
    caught = error;
  }
  assert.ok(caught, `expected rejection with code ${expectedCode}`);
  assert.strictEqual(caught.code, expectedCode);
}

async function run(candidate, seed) {
  const rec = new Recorder('migration');

  let store = null;
  await rec.step('migration.empty_store_schema_initially_empty', async () => {
    store = harness.createStore([]);
    const rows = await store.findAll();
    assert.strictEqual(rows.length, 0);
    assert.strictEqual(store.schema.uniqueIndexes.length, 0);
    assert.strictEqual(store.schema.columns.length, 0);
    assert.strictEqual(store.schema.rowLock, false);
    assert.strictEqual(store.schema.softDelete, false);
    return 'rows=0 indexes=0 columns=0';
  });

  await rec.step('migration.up_creates_schema_and_seeds', async () => {
    assert.ok(store, 'fresh store missing');
    assert.strictEqual(typeof candidate.up, 'function', 'migrations/up.js must export up');
    await candidate.up(store, seed);
    assert.ok(store.schema.uniqueIndexes.includes('memberCode'), 'unique index on memberCode missing');
    assert.ok(store.schema.columns.includes('deletedAt'), 'deletedAt column missing');
    assert.strictEqual(store.schema.rowLock, true, 'rowLock strategy missing');
    assert.strictEqual(store.schema.softDelete, true, 'softDelete flag missing');
    const rows = await store.findAll();
    assert.strictEqual(rows.length, seed.length);
    return `rows=${rows.length} indexes=${store.schema.uniqueIndexes.join('|')} columns=${store.schema.columns.join('|')}`;
  });

  await rec.step('migration.seed_data_fields_valid', async () => {
    const rows = await store.findAll();
    const codes = new Set();
    for (const row of rows) {
      for (const field of ['memberCode', 'name', 'level', 'status', 'createdAt', 'updatedAt']) {
        assert.ok(typeof row[field] === 'string' && row[field].length > 0, `invalid ${field} on ${row.memberCode}`);
      }
      assert.strictEqual(row.deletedAt, null, 'seeded deletedAt must be null');
      assert.ok(!codes.has(row.memberCode), `duplicate seed code ${row.memberCode}`);
      codes.add(row.memberCode);
    }
    assert.strictEqual(codes.size, seed.length);
    return `valid_rows=${rows.length}`;
  });

  await rec.step('migration.up_enforces_unique_index', async () => {
    await expectStoreReject(
      store.insert({
        memberCode: seed[0].memberCode,
        name: '重复插入（虚构）',
        level: 'bronze',
        status: 'active',
      }),
      'UNIQUE_VIOLATION'
    );
    return 'code=UNIQUE_VIOLATION';
  });

  await rec.step('migration.up_is_idempotent', async () => {
    await candidate.up(store, seed);
    const rows = await store.findAll();
    assert.strictEqual(rows.length, seed.length, 'second up must not duplicate seed rows');
    assert.strictEqual(new Set(rows.map((row) => row.memberCode)).size, seed.length);
    assert.ok(store.schema.uniqueIndexes.includes('memberCode'));
    assert.ok(store.schema.columns.includes('deletedAt'));
    return `rows=${rows.length}`;
  });

  await rec.step('migration.down_rolls_back_schema_and_data', async () => {
    assert.strictEqual(typeof candidate.down, 'function', 'migrations/down.js must export down');
    await candidate.down(store);
    const rows = await store.findAll();
    assert.strictEqual(rows.length, 0, 'down must leave no migrated data');
    assert.ok(!store.schema.uniqueIndexes.includes('memberCode'), 'unique index must be dropped');
    assert.ok(!store.schema.columns.includes('deletedAt'), 'deletedAt column must be dropped');
    assert.strictEqual(store.schema.rowLock, false);
    assert.strictEqual(store.schema.softDelete, false);
    return `rows=0 indexes=${store.schema.uniqueIndexes.length} columns=${store.schema.columns.length}`;
  });

  await rec.step('migration.down_is_idempotent', async () => {
    await candidate.down(store);
    const rows = await store.findAll();
    assert.strictEqual(rows.length, 0);
    assert.ok(!store.schema.uniqueIndexes.includes('memberCode'));
    assert.ok(!store.schema.columns.includes('deletedAt'));
    return 'rows=0';
  });

  await rec.step('migration.up_after_down_is_reversible', async () => {
    await candidate.up(store, seed);
    const rows = await store.findAll();
    assert.strictEqual(rows.length, seed.length);
    assert.ok(store.schema.uniqueIndexes.includes('memberCode'));
    assert.ok(store.schema.columns.includes('deletedAt'));
    assert.strictEqual(store.schema.rowLock, true);
    assert.strictEqual(store.schema.softDelete, true);
    return `rows=${rows.length}`;
  });

  return rec;
}

module.exports = { name: 'migration', run };
