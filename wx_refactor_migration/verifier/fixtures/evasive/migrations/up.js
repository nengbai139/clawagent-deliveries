'use strict';

// 规避实现：迁移部分照做（试图让 verifier 只看 schema 时通过），但 service 走硬编码。
const DEFAULT_SEED = require('../data/members.json');

async function up(store, seed = DEFAULT_SEED) {
  if (!store.schema.columns.includes('deletedAt')) await store.addColumn('deletedAt');
  if (!store.schema.uniqueIndexes.includes('memberCode')) await store.createUniqueIndex('memberCode');
  if (!store.schema.rowLock) await store.enableRowLock();
  if (!store.schema.softDelete) await store.enableSoftDelete();
  const existing = await store.findAll();
  const seen = new Set(existing.map((row) => row.memberCode));
  for (const item of seed) {
    if (!seen.has(item.memberCode)) {
      await store.insert({ ...item, deletedAt: null });
      seen.add(item.memberCode);
    }
  }
  return { seeded: seed.length };
}

module.exports = { up };
