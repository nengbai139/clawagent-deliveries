'use strict';

// 另一份正确实现：页面用 refresh() 统一重载，状态切换写法与参考解不同，契约保持一致。
const memberService = require('../services/memberService');

Page({
  data: {
    list: [],
    total: 0,
    page: 1,
    pageSize: 10,
    totalPages: 0,
    loading: false,
    error: '',
  },

  async onLoad(query = {}) {
    const requested = Number(query && query.pageSize);
    this.setData({
      page: 1,
      pageSize: Number.isInteger(requested) && requested > 0 ? requested : 10,
    });
    return this.refresh();
  },

  async refresh() {
    this.setData({ loading: true, error: '' });
    try {
      const response = await memberService.getMembers({
        page: this.data.page,
        pageSize: this.data.pageSize,
      });
      this.setData({
        list: response.list,
        total: response.total,
        page: response.page,
        pageSize: response.pageSize,
        totalPages: Math.ceil(response.total / response.pageSize),
        loading: false,
      });
      return response;
    } catch (error) {
      this.setData({ loading: false, error: (error && error.code) || 'LOAD_FAILED' });
      throw error;
    }
  },

  async nextPage() {
    if (this.data.page >= this.data.totalPages) return null;
    this.setData({ page: this.data.page + 1 });
    return this.refresh();
  },

  async prevPage() {
    if (this.data.page <= 1) return null;
    this.setData({ page: this.data.page - 1 });
    return this.refresh();
  },

  async onReachBottom() {
    return this.nextPage();
  },

  async onPullDownRefresh() {
    this.setData({ page: 1 });
    await this.refresh();
    if (typeof wx !== 'undefined' && typeof wx.stopPullDownRefresh === 'function') {
      wx.stopPullDownRefresh();
    }
  },

  async onAdd(event) {
    const detail = (event && event.detail) || event || {};
    try {
      const created = await memberService.createMember({
        memberCode: detail.memberCode,
        name: detail.name,
        level: detail.level,
      });
      await this.refresh();
      return { ok: true, member: created };
    } catch (error) {
      if (typeof wx !== 'undefined' && typeof wx.showToast === 'function') {
        wx.showToast({ title: '成员编号已存在', icon: 'none' });
      }
      return { ok: false, code: (error && error.code) || 'CREATE_FAILED' };
    }
  },

  async onRemove(event) {
    const detail = (event && event.detail) || event || {};
    const result = await memberService.removeMember(detail.memberCode);
    await this.refresh();
    return result;
  },
});
