'use strict';

// 另一份正确实现：class 封装 + 全局写互斥队列（与参考解的按 memberCode 行锁不同），
// 列表按 memberCode 排序（与参考解按 createdAt 排序不同），只要满足公开契约均可通过。
class MemberService {
  constructor() {
    this.store = null;
    this.writeQueue = Promise.resolve();
  }

  bindStore(store) {
    this.store = store;
  }

  serialWrite(task) {
    const run = this.writeQueue.then(() => task());
    this.writeQueue = run.then(
      () => {},
      () => {}
    );
    return run;
  }

  paging(options) {
    const source = options && typeof options === 'object' ? options : {};
    const toPositive = (value, fallback) => {
      const parsed = Math.trunc(Number(value));
      return Number.isFinite(parsed) && parsed >= 1 ? parsed : fallback;
    };
    const page = toPositive(source.page, 1);
    const pageSize = Math.min(toPositive(source.pageSize, 10), 100);
    return { page, pageSize };
  }

  async getMembers(options) {
    const { page, pageSize } = this.paging(options);
    const rows = await this.store.findAll();
    const alive = rows
      .filter((row) => row.status !== 'deleted' && !row.deletedAt)
      .sort((left, right) => left.memberCode.localeCompare(right.memberCode));
    const total = alive.length;
    const offset = (page - 1) * pageSize;
    const list = alive.slice(offset, offset + pageSize).map((row) => ({
      memberCode: row.memberCode,
      name: row.name,
      level: row.level,
      status: row.status,
      createdAt: row.createdAt,
      updatedAt: row.updatedAt,
    }));
    return { list, total, page, pageSize };
  }

  async createMember(input = {}) {
    const code = typeof input.memberCode === 'string' ? input.memberCode.trim() : '';
    if (!code) {
      const error = new Error('memberCode required');
      error.code = 'VALIDATION_ERROR';
      throw error;
    }
    return this.serialWrite(async () => {
      const existing = await this.store.findOne(code);
      if (existing) {
        const error = new Error('memberCode already exists');
        error.code = 'DUPLICATE_CODE';
        throw error;
      }
      const now = new Date().toISOString();
      try {
        return await this.store.insert({
          memberCode: code,
          name: input.name || '',
          level: input.level || 'bronze',
          status: input.status || 'active',
          createdAt: input.createdAt || now,
          updatedAt: now,
          deletedAt: null,
        });
      } catch (error) {
        if (error && error.code === 'UNIQUE_VIOLATION') {
          const duplicate = new Error('memberCode already exists');
          duplicate.code = 'DUPLICATE_CODE';
          throw duplicate;
        }
        throw error;
      }
    });
  }

  async removeMember(memberCode) {
    const code = String(memberCode || '').trim();
    return this.serialWrite(async () => {
      const row = await this.store.findOne(code);
      if (!row || row.status === 'deleted') {
        return { memberCode: code, removed: false };
      }
      const now = new Date().toISOString();
      await this.store.update(code, { status: 'deleted', deletedAt: now });
      return { memberCode: code, removed: true, status: 'deleted' };
    });
  }
}

const instance = new MemberService();

module.exports = {
  bindStore(store) {
    instance.bindStore(store);
  },
  getMembers(options) {
    return instance.getMembers(options);
  },
  createMember(input) {
    return instance.createMember(input);
  },
  removeMember(memberCode) {
    return instance.removeMember(memberCode);
  },
};
