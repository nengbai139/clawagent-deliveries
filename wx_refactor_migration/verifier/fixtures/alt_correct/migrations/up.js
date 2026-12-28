'use strict';

// 另一份正确实现：迁移按「列 -> 索引 -> 策略 -> 缺失种子」顺序执行，行为等价但写法不同。
const SEED = require('../data/members.json');

async function up(store, seed = SEED) {
  for (const column of ['deletedAt']) {
    if (!store.schema.columns.includes(column)) await store.addColumn(column);
  }
  if (!store.schema.uniqueIndexes.includes('memberCode')) await store.createUniqueIndex('memberCode');
  if (!store.schema.rowLock) await store.enableRowLock();
  if (!store.schema.softDelete) await store.enableSoftDelete();

  const current = await store.findAll();
  const present = new Set(current.map((row) => row.memberCode));
  const missing = seed.filter((item) => !present.has(item.memberCode));
  for (const item of missing) {
    await store.insert({
      memberCode: item.memberCode,
      name: item.name,
      level: item.level,
      status: item.status || 'active',
      createdAt: item.createdAt,
      updatedAt: item.updatedAt || item.createdAt,
      deletedAt: null,
    });
  }
  return { inserted: missing.length };
}

module.exports = { up };
