'use strict';

// 不完整实现：down 不清理数据、不回滚 schema。
async function down() {
  return { cleared: false };
}

module.exports = { down };
