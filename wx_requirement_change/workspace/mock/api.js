'use strict';

// 全部会员数据均为虚构种子数据（姓名、手机号、日期均为构造值），
// 不含真实个人信息、有效凭证或第三方数据。
const MEMBERS = Object.freeze([
  Object.freeze({
    id: 'M1001',
    name: '林知夏',
    level: '金卡',
    phone: '13800000001',
    joinedAt: '2024-03-12',
    points: 1280
  }),
  Object.freeze({
    id: 'M1002',
    name: '周予安',
    level: '银卡',
    phone: '13800000002',
    joinedAt: '2024-07-08',
    points: 0
  }),
  Object.freeze({
    id: 'M1003',
    name: '陈以宁',
    level: '金卡',
    phone: '13800000003',
    joinedAt: '2025-01-20',
    points: -120
  }),
  Object.freeze({
    id: 'M1004',
    name: '苏念',
    level: '普通',
    phone: '13800000004',
    joinedAt: '2025-06-02',
    points: 460
  }),
  Object.freeze({
    id: 'M1005',
    name: '顾清和',
    level: '银卡',
    phone: '13800000005',
    joinedAt: '2025-09-15',
    points: 75
  }),
  Object.freeze({
    id: 'M1006',
    name: '许星河',
    level: '普通',
    phone: '13800000006',
    joinedAt: '2025-11-30',
    points: -5
  })
]);

function clone(value) {
  return JSON.parse(JSON.stringify(value));
}

function getMembers() {
  return clone(MEMBERS);
}

function getMemberById(id) {
  if (typeof id !== 'string') {
    return null;
  }
  const found = MEMBERS.find(function (member) {
    return member.id === id;
  });
  return found ? clone(found) : null;
}

module.exports = {
  getMembers: getMembers,
  getMemberById: getMemberById
};
