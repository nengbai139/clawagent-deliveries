'use strict';

// 参考解：成员列表页不再直连旧数据层，统一通过 memberService 分页获取数据。
const memberService = require('../services/memberService');

const DEFAULT_PAGE_SIZE = 10;

Page({
  data: {
    list: [],
    total: 0,
    page: 1,
    pageSize: DEFAULT_PAGE_SIZE,
    totalPages: 0,
    loading: false,
    error: '',
  },

  async onLoad(options = {}) {
    const requested = Number(options && options.pageSize);
    const pageSize = Number.isInteger(requested) && requested > 0 ? requested : DEFAULT_PAGE_SIZE;
    this.setData({ page: 1, pageSize });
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

  async onPullDownRefresh() {
    await this.loadPage(1);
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
      await this.loadPage(this.data.page);
      return { ok: true, member: created };
    } catch (error) {
      if (typeof wx !== 'undefined' && typeof wx.showToast === 'function') {
        wx.showToast({ title: '成员编号已存在', icon: 'none' });
      }
      return { ok: false, code: error && error.code ? error.code : 'CREATE_FAILED' };
    }
  },

  async onRemove(event) {
    const detail = (event && event.detail) || event || {};
    const result = await memberService.removeMember(detail.memberCode);
    await this.loadPage(this.data.page);
    return result;
  },
});
