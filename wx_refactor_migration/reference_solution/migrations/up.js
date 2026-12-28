'use strict';

// 迁移 up：建立 memberCode 唯一约束、软删除 deletedAt 字段、行锁策略，并幂等写入种子数据。
const DEFAULT_SEED = require('../data/members.json');

async function up(store, seed = DEFAULT_SEED) {
  const stats = { columnAdded: false, indexCreated: false, rowLockEnabled: false, softDeleteEnabled: false, seeded: 0 };

  if (!store.schema.columns.includes('deletedAt')) {
    await store.addColumn('deletedAt');
    stats.columnAdded = true;
  } else if (typeof store.addColumn === 'function') {
    // 幂等：即使列已声明，也确保历史行补齐 deletedAt = null
    await store.addColumn('deletedAt');
  }

  if (!store.schema.uniqueIndexes.includes('memberCode')) {
    await store.createUniqueIndex('memberCode');
    stats.indexCreated = true;
  }
  if (!store.schema.rowLock) {
    await store.enableRowLock();
    stats.rowLockEnabled = true;
  }
  if (!store.schema.softDelete) {
    await store.enableSoftDelete();
    stats.softDeleteEnabled = true;
  }

  const existing = await store.findAll();
  const seen = new Set(existing.map((row) => row.memberCode));
  for (const item of seed) {
    if (seen.has(item.memberCode)) continue;
    await store.insert({
      memberCode: item.memberCode,
      name: item.name,
      level: item.level,
      status: item.status || 'active',
      createdAt: item.createdAt,
      updatedAt: item.updatedAt || item.createdAt,
      deletedAt: null,
    });
    seen.add(item.memberCode);
    stats.seeded += 1;
  }
  return stats;
}

module.exports = { up };
