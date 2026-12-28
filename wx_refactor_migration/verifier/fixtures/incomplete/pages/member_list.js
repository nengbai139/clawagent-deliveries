'use strict';

const memberService = require('../services/memberService');

Page({
  data: { list: [], total: 0, page: 1, pageSize: 0, totalPages: 0, loading: false, error: '' },

  async onLoad() {
    const result = await memberService.getMembers();
    this.setData({ list: result.list, total: result.total, page: 1, pageSize: result.pageSize });
    return result;
  },

  async nextPage() {
    return null;
  },

  async prevPage() {
    return null;
  },

  async onReachBottom() {
    return null;
  },

  async onRemove(event) {
    const detail = (event && event.detail) || event || {};
    const result = await memberService.removeMember(detail.memberCode);
    await this.onLoad();
    return result;
  },

  async onAdd(event) {
    const detail = (event && event.detail) || event || {};
    await memberService.createMember(detail);
    await this.onLoad();
    return { ok: true };
  },
});
