'use strict';

// 迁移 down：回滚 schema（唯一约束 / deletedAt 列 / 行锁 / 软删除标记）并清空迁移数据，保证无残留。
async function down(store) {
  await store.clear();
  if (store.schema.softDelete) await store.disableSoftDelete();
  if (store.schema.columns.includes('deletedAt')) await store.dropColumn('deletedAt');
  if (store.schema.uniqueIndexes.includes('memberCode')) await store.dropUniqueIndex('memberCode');
  if (store.schema.rowLock) await store.disableRowLock();
  return { cleared: true };
}

module.exports = { down };
