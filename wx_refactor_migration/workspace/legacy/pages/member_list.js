'use strict';

// 旧版成员列表页：页面与数据层直连，一次全量拉取，无分页、无并发保护、硬删除。
const api = require('../utils/api');

Page({
  data: {
    list: [],
    total: 0,
  },

  onLoad() {
    const all = api.getMembers(); // 无 page/pageSize 参数，全量拉取
    this.setData({ list: all, total: all.length });
    return { list: all, total: all.length };
  },

  onAdd(event) {
    const detail = (event && event.detail) || event || {};
    api.addMember(detail); // 无唯一约束校验
    this.onLoad();
    return { ok: true };
  },

  onRemove(event) {
    const detail = (event && event.detail) || event || {};
    api.deleteMember(detail.memberCode); // 硬删除
    this.onLoad();
    return { ok: true };
  },
});
