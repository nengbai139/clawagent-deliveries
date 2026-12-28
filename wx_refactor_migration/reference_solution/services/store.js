'use strict';

// 参考解的本地内存 Store 实现（接口与 verifier 注入的 Store 一致）。
// 在真实小程序中可替换为 wx.cloud.database / 后端接口，只需保持同一接口契约。

function clone(value) {
  return value === undefined ? undefined : JSON.parse(JSON.stringify(value));
}

function storeError(code, message) {
  const error = new Error(message || code);
  error.code = code;
  return error;
}

function createStore(initialRows = []) {
  const rows = clone(initialRows) || [];
  const schema = {
    uniqueIndexes: [],
    columns: [],
    rowLock: false,
    softDelete: false,
  };

  return {
    rows,
    schema,

    findAll() {
      return clone(rows);
    },

    findOne(memberCode) {
      const found = rows.find((row) => row.memberCode === memberCode);
      return found ? clone(found) : null;
    },

    insert(input) {
      if (!input || typeof input.memberCode !== 'string' || !input.memberCode.trim()) {
        throw storeError('VALIDATION_ERROR', 'memberCode 不能为空');
      }
      for (const field of schema.uniqueIndexes) {
        if (rows.some((row) => row[field] === input[field])) {
          throw storeError('UNIQUE_VIOLATION', `${field} 唯一约束冲突`);
        }
      }
      const now = new Date().toISOString();
      const stored = {
        memberCode: input.memberCode,
        name: input.name || '',
        level: input.level || 'bronze',
        status: input.status || 'active',
        createdAt: input.createdAt || now,
        updatedAt: input.updatedAt || now,
        deletedAt: Object.prototype.hasOwnProperty.call(input, 'deletedAt') ? input.deletedAt : null,
      };
      rows.push(stored);
      return clone(stored);
    },

    update(memberCode, patch) {
      const target = rows.find((row) => row.memberCode === memberCode);
      if (!target) throw storeError('NOT_FOUND', 'memberCode 不存在');
      Object.assign(target, clone(patch), { updatedAt: new Date().toISOString() });
      return clone(target);
    },

    remove(memberCode) {
      const index = rows.findIndex((row) => row.memberCode === memberCode);
      if (index === -1) return false;
      rows.splice(index, 1);
      return true;
    },

    clear() {
      rows.length = 0;
      return true;
    },

    createUniqueIndex(field) {
      const seen = new Set();
      for (const row of rows) {
        if (seen.has(row[field])) throw storeError('UNIQUE_VIOLATION', `${field} 已存在重复值`);
        seen.add(row[field]);
      }
      if (!schema.uniqueIndexes.includes(field)) schema.uniqueIndexes.push(field);
      return true;
    },

    dropUniqueIndex(field) {
      const index = schema.uniqueIndexes.indexOf(field);
      if (index !== -1) schema.uniqueIndexes.splice(index, 1);
      return true;
    },

    addColumn(name) {
      if (!schema.columns.includes(name)) schema.columns.push(name);
      for (const row of rows) {
        if (!Object.prototype.hasOwnProperty.call(row, name)) row[name] = null;
      }
      return true;
    },

    dropColumn(name) {
      const index = schema.columns.indexOf(name);
      if (index !== -1) schema.columns.splice(index, 1);
      for (const row of rows) delete row[name];
      return true;
    },

    enableRowLock() {
      schema.rowLock = true;
      return true;
    },

    disableRowLock() {
      schema.rowLock = false;
      return true;
    },

    enableSoftDelete() {
      schema.softDelete = true;
      return true;
    },

    disableSoftDelete() {
      schema.softDelete = false;
      return true;
    },
  };
}

module.exports = { createStore };
