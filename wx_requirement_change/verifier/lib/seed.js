'use strict';

// 初始 workspace 的虚构种子数据（独立于候选实现硬编码在 verifier 里，
// 用于回归对比：候选实现不得改动既有会员字段与取值）。
const MEMBERS = Object.freeze([
  Object.freeze({ id: 'M1001', name: '林知夏', level: '金卡', phone: '13800000001', joinedAt: '2024-03-12', points: 1280 }),
  Object.freeze({ id: 'M1002', name: '周予安', level: '银卡', phone: '13800000002', joinedAt: '2024-07-08', points: 0 }),
  Object.freeze({ id: 'M1003', name: '陈以宁', level: '金卡', phone: '13800000003', joinedAt: '2025-01-20', points: -120 }),
  Object.freeze({ id: 'M1004', name: '苏念', level: '普通', phone: '13800000004', joinedAt: '2025-06-02', points: 460 }),
  Object.freeze({ id: 'M1005', name: '顾清和', level: '银卡', phone: '13800000005', joinedAt: '2025-09-15', points: 75 }),
  Object.freeze({ id: 'M1006', name: '许星河', level: '普通', phone: '13800000006', joinedAt: '2025-11-30', points: -5 })
]);

module.exports = { MEMBERS: MEMBERS };
