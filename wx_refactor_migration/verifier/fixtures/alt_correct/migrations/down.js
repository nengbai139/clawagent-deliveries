'use strict';

// 另一份正确实现：逐行 remove 清空数据，再逐一回滚 schema 标记。
async function down(store) {
  const rows = await store.findAll();
  for (const row of rows) {
    await store.remove(row.memberCode);
  }
  await store.disableSoftDelete();
  await store.dropColumn('deletedAt');
  await store.dropUniqueIndex('memberCode');
  await store.disableRowLock();
  return { removedRows: rows.length };
}

module.exports = { down };
