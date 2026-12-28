'use strict';

// 参考解：统一成员数据访问服务。
// - 分页口径：getMembers({page, pageSize}) -> {list, total, page, pageSize}
// - 唯一约束：createMember 冲突抛 DUPLICATE_CODE
// - 软删除：removeMember 仅更新 status='deleted' 与 deletedAt
// - 并发边界：同一 memberCode 的写入通过行锁串行化，并由 Store 唯一索引兜底

const { createStore } = require('./store');

const DEFAULT_PAGE_SIZE = 10;
const MAX_PAGE_SIZE = 100;

let boundStore = null;
let fallbackStore = null;

// 按 memberCode 串行化的行锁（整条 Promise 链就是锁队列）。
const lockChains = new Map();

function bindStore(store) {
  boundStore = store;
}

function resolveStore() {
  if (boundStore) return boundStore;
  if (!fallbackStore) fallbackStore = createStore([]);
  return fallbackStore;
}

function duplicateError(memberCode) {
  const error = new Error(`memberCode 已存在: ${memberCode}`);
  error.code = 'DUPLICATE_CODE';
  return error;
}

function normalizePositiveInt(value, fallback) {
  const parsed = Number(value);
  if (!Number.isInteger(parsed) || parsed < 1) return fallback;
  return parsed;
}

function normalizePaging(options) {
  const source = options && typeof options === 'object' ? options : {};
  const page = normalizePositiveInt(source.page, 1);
  const rawPageSize = normalizePositiveInt(source.pageSize, DEFAULT_PAGE_SIZE);
  const pageSize = Math.min(rawPageSize, MAX_PAGE_SIZE);
  return { page, pageSize };
}

function isDeleted(row) {
  return row.status === 'deleted' || row.deletedAt != null;
}

function present(row) {
  return {
    memberCode: row.memberCode,
    name: row.name,
    level: row.level,
    status: row.status,
    createdAt: row.createdAt,
    updatedAt: row.updatedAt,
  };
}

function withRowLock(memberCode, task) {
  const key = String(memberCode);
  const previous = lockChains.get(key) || Promise.resolve();
  const result = previous.catch(() => {}).then(() => task());
  const tail = result.catch(() => {});
  lockChains.set(key, tail);
  tail.then(() => {
    if (lockChains.get(key) === tail) lockChains.delete(key);
  });
  return result;
}

async function getMembers(options = {}) {
  const { page, pageSize } = normalizePaging(options);
  const store = resolveStore();
  const rows = await store.findAll();
  const active = rows
    .filter((row) => !isDeleted(row))
    .sort((a, b) => {
      const byCreated = String(a.createdAt || '').localeCompare(String(b.createdAt || ''));
      return byCreated !== 0 ? byCreated : String(a.memberCode).localeCompare(String(b.memberCode));
    });
  const total = active.length;
  const start = (page - 1) * pageSize;
  const list = active.slice(start, start + pageSize).map(present);
  return { list, total, page, pageSize };
}

async function createMember(input = {}) {
  const memberCode = typeof input.memberCode === 'string' ? input.memberCode.trim() : '';
  if (!memberCode) {
    const error = new Error('memberCode 不能为空');
    error.code = 'VALIDATION_ERROR';
    throw error;
  }
  const store = resolveStore();
  return withRowLock(memberCode, async () => {
    const existing = await store.findOne(memberCode);
    if (existing) throw duplicateError(memberCode);
    const now = new Date().toISOString();
    try {
      return await store.insert({
        memberCode,
        name: input.name || '',
        level: input.level || 'bronze',
        status: input.status || 'active',
        createdAt: input.createdAt || now,
        updatedAt: now,
        deletedAt: null,
      });
    } catch (error) {
      if (error && error.code === 'UNIQUE_VIOLATION') throw duplicateError(memberCode);
      throw error;
    }
  });
}

async function removeMember(memberCode) {
  const code = typeof memberCode === 'string' ? memberCode.trim() : memberCode;
  const store = resolveStore();
  return withRowLock(code, async () => {
    const target = await store.findOne(code);
    if (!target || isDeleted(target)) {
      return { memberCode: code, removed: false };
    }
    const now = new Date().toISOString();
    await store.update(code, { status: 'deleted', deletedAt: now, updatedAt: now });
    return { memberCode: code, removed: true, status: 'deleted' };
  });
}

module.exports = { bindStore, getMembers, createMember, removeMember };
