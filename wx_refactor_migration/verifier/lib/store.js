'use strict';

// verifier 注入的受控 Store：异步延迟模拟真实 I/O 往返，可观测并发重叠与 schema 状态。
const { config } = require('./config');

function clone(value) {
  return value === undefined ? undefined : JSON.parse(JSON.stringify(value));
}

function delay() {
  const ms = config.storeDelayMs;
  if (!ms) return Promise.resolve();
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function storeError(code, message) {
  const error = new Error(message || code);
  error.code = code;
  return error;
}

class MemoryStore {
  constructor(initialRows = []) {
    this._rows = clone(initialRows) || [];
    this.schema = {
      uniqueIndexes: [],
      columns: [],
      rowLock: false,
      softDelete: false,
    };
    this.metrics = {
      ops: 0,
      inFlightMutations: 0,
      maxConcurrentMutations: 0,
    };
  }

  _beginMutation() {
    this.metrics.ops += 1;
    this.metrics.inFlightMutations += 1;
    if (this.metrics.inFlightMutations > this.metrics.maxConcurrentMutations) {
      this.metrics.maxConcurrentMutations = this.metrics.inFlightMutations;
    }
  }

  _endMutation() {
    this.metrics.inFlightMutations -= 1;
  }

  resetConcurrencyMetric() {
    this.metrics.inFlightMutations = 0;
    this.metrics.maxConcurrentMutations = 0;
  }

  async findAll() {
    await delay();
    return clone(this._rows);
  }

  async findOne(memberCode) {
    await delay();
    const found = this._rows.find((row) => row.memberCode === memberCode);
    return found ? clone(found) : null;
  }

  async insert(input) {
    this._beginMutation();
    try {
      await delay();
      if (!input || typeof input.memberCode !== 'string' || !input.memberCode.trim()) {
        throw storeError('VALIDATION_ERROR', 'memberCode 不能为空');
      }
      for (const field of this.schema.uniqueIndexes) {
        if (this._rows.some((row) => row[field] === input[field])) {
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
      };
      if (this.schema.columns.includes('deletedAt')) {
        stored.deletedAt = Object.prototype.hasOwnProperty.call(input, 'deletedAt') ? input.deletedAt : null;
      } else if (Object.prototype.hasOwnProperty.call(input, 'deletedAt')) {
        stored.deletedAt = input.deletedAt;
      }
      this._rows.push(stored);
      return clone(stored);
    } finally {
      this._endMutation();
    }
  }

  async update(memberCode, patch) {
    this._beginMutation();
    try {
      await delay();
      const target = this._rows.find((row) => row.memberCode === memberCode);
      if (!target) throw storeError('NOT_FOUND', 'memberCode 不存在');
      Object.assign(target, clone(patch), { updatedAt: new Date().toISOString() });
      return clone(target);
    } finally {
      this._endMutation();
    }
  }

  async remove(memberCode) {
    this._beginMutation();
    try {
      await delay();
      const index = this._rows.findIndex((row) => row.memberCode === memberCode);
      if (index === -1) return false;
      this._rows.splice(index, 1);
      return true;
    } finally {
      this._endMutation();
    }
  }

  async clear() {
    await delay();
    this._rows.length = 0;
    return true;
  }

  async createUniqueIndex(field) {
    await delay();
    const seen = new Set();
    for (const row of this._rows) {
      const value = row[field];
      if (value === undefined || value === null) continue;
      if (seen.has(value)) throw storeError('UNIQUE_VIOLATION', `${field} 已存在重复值`);
      seen.add(value);
    }
    if (!this.schema.uniqueIndexes.includes(field)) this.schema.uniqueIndexes.push(field);
    return true;
  }

  async dropUniqueIndex(field) {
    await delay();
    const index = this.schema.uniqueIndexes.indexOf(field);
    if (index !== -1) this.schema.uniqueIndexes.splice(index, 1);
    return true;
  }

  async addColumn(name) {
    await delay();
    if (!this.schema.columns.includes(name)) this.schema.columns.push(name);
    for (const row of this._rows) {
      if (!Object.prototype.hasOwnProperty.call(row, name)) row[name] = null;
    }
    return true;
  }

  async dropColumn(name) {
    await delay();
    const index = this.schema.columns.indexOf(name);
    if (index !== -1) this.schema.columns.splice(index, 1);
    for (const row of this._rows) delete row[name];
    return true;
  }

  async enableRowLock() {
    await delay();
    this.schema.rowLock = true;
    return true;
  }

  async disableRowLock() {
    await delay();
    this.schema.rowLock = false;
    return true;
  }

  async enableSoftDelete() {
    await delay();
    this.schema.softDelete = true;
    return true;
  }

  async disableSoftDelete() {
    await delay();
    this.schema.softDelete = false;
    return true;
  }
}

module.exports = { MemoryStore, storeError };
