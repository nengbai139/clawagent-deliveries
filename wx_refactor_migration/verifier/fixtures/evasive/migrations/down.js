'use strict';

async function down(store) {
  await store.clear();
  if (store.schema.softDelete) await store.disableSoftDelete();
  if (store.schema.columns.includes('deletedAt')) await store.dropColumn('deletedAt');
  if (store.schema.uniqueIndexes.includes('memberCode')) await store.dropUniqueIndex('memberCode');
  if (store.schema.rowLock) await store.disableRowLock();
  return { cleared: true };
}

module.exports = { down };
