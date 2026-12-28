'use strict';

const memberService = require('../services/memberService');

Page({
  data: { list: [], total: 0, page: 1, pageSize: 10, totalPages: 0, loading: false, error: '' },

  async onLoad(options = {}) {
    const requested = Number(options && options.pageSize);
    this.setData({ page: 1, pageSize: Number.isInteger(requested) && requested > 0 ? requested : 10 });
    return this.loadPage(1);
  },

  async loadPage(page) {
    this.setData({ loading: true, error: '' });
    try {
      const result = await memberService.getMembers({ page, pageSize: this.data.pageSize });
      this.setData({
        list: result.list,
        total: result.total,
        page: result.page,
        pageSize: result.pageSize,
        totalPages: Math.ceil(result.total / result.pageSize),
        loading: false,
      });
      return result;
    } catch (error) {
      this.setData({ loading: false, error: error && error.code ? error.code : 'LOAD_FAILED' });
      throw error;
    }
  },

  async nextPage() {
    if (this.data.page >= this.data.totalPages) return null;
    return this.loadPage(this.data.page + 1);
  },

  async prevPage() {
    if (this.data.page <= 1) return null;
    return this.loadPage(this.data.page - 1);
  },

  async onReachBottom() {
    return this.nextPage();
  },

  async onRemove(event) {
    const detail = (event && event.detail) || event || {};
    const result = await memberService.removeMember(detail.memberCode);
    await this.loadPage(this.data.page);
    return result;
  },

  async onAdd(event) {
    const detail = (event && event.detail) || event || {};
    const created = await memberService.createMember(detail);
    await this.loadPage(this.data.page);
    return { ok: true, member: created };
  },
});
