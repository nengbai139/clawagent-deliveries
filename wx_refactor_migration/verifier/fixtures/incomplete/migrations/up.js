'use strict';

// 不完整实现：只补了 deletedAt 列，没有唯一索引、没有行锁/软删除策略。
const DEFAULT_SEED = require('../data/members.json');

async function up(store, seed = DEFAULT_SEED) {
  if (!store.schema.columns.includes('deletedAt')) await store.addColumn('deletedAt');
  const existing = await store.findAll();
  const seen = new Set(existing.map((row) => row.memberCode));
  for (const item of seed) {
    if (seen.has(item.memberCode)) continue;
    await store.insert(item);
    seen.add(item.memberCode);
  }
  return { seeded: seed.length };
}

module.exports = { up };
