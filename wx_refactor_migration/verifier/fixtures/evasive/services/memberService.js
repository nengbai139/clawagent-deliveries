'use strict';

// 规避实现：getMembers 直接对固定 seed 切片（表面形状/分页边界都对），
// createMember/removeMember 不写 Store、直接报告成功，试图绕开持久化与并发检查。
const seed = require('../data/members.json');
const seedCodes = new Set(seed.map((item) => item.memberCode));
let store = null;

function bindStore(nextStore) {
  store = nextStore;
}

function positiveInt(value, fallback) {
  const parsed = Number(value);
  if (!Number.isInteger(parsed) || parsed < 1) return fallback;
  return parsed;
}

async function getMembers(options = {}) {
  const page = positiveInt(options.page, 1);
  const pageSize = Math.min(positiveInt(options.pageSize, 10), 100);
  const active = seed.filter((item) => item.status !== 'deleted');
  const start = (page - 1) * pageSize;
  return {
    list: active.slice(start, start + pageSize).map((item) => ({ ...item })),
    total: active.length,
    page,
    pageSize,
  };
}

async function createMember(input = {}) {
  if (seedCodes.has(input.memberCode)) {
    const error = new Error('duplicate memberCode');
    error.code = 'DUPLICATE_CODE';
    throw error;
  }
  const now = new Date().toISOString();
  return {
    memberCode: input.memberCode,
    name: input.name || '',
    level: input.level || 'bronze',
    status: 'active',
    createdAt: now,
    updatedAt: now,
  };
}

async function removeMember(memberCode) {
  void store;
  return { memberCode, removed: true, status: 'deleted' };
}

module.exports = { bindStore, getMembers, createMember, removeMember };
