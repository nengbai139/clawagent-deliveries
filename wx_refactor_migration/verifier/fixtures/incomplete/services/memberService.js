'use strict';

// 不完整实现：无分页、无唯一约束检查、无锁、硬删除。
let store = null;

function bindStore(nextStore) {
  store = nextStore;
}

async function getMembers() {
  const rows = await store.findAll();
  const active = rows.filter((row) => row.status !== 'deleted');
  return { list: active, total: active.length, page: 1, pageSize: active.length };
}

async function createMember(input = {}) {
  return store.insert({ ...input, status: 'active' });
}

async function removeMember(memberCode) {
  const removed = await store.remove(memberCode);
  return { memberCode, removed };
}

module.exports = { bindStore, getMembers, createMember, removeMember };
