'use strict';

// 全部会员与积分明细数据均为虚构种子数据，不含真实个人信息、凭证或第三方数据。
const MEMBERS = Object.freeze([
  Object.freeze({ id: 'M1001', name: '林知夏', level: '金卡', phone: '13800000001', joinedAt: '2024-03-12', points: 1280 }),
  Object.freeze({ id: 'M1002', name: '周予安', level: '银卡', phone: '13800000002', joinedAt: '2024-07-08', points: 0 }),
  Object.freeze({ id: 'M1003', name: '陈以宁', level: '金卡', phone: '13800000003', joinedAt: '2025-01-20', points: -120 }),
  Object.freeze({ id: 'M1004', name: '苏念', level: '普通', phone: '13800000004', joinedAt: '2025-06-02', points: 460 }),
  Object.freeze({ id: 'M1005', name: '顾清和', level: '银卡', phone: '13800000005', joinedAt: '2025-09-15', points: 75 }),
  Object.freeze({ id: 'M1006', name: '许星河', level: '普通', phone: '13800000006', joinedAt: '2025-11-30', points: -5 })
]);

// 每个会员的积分流水（按时间倒序）。约束：
//   sum(delta) === member.points，且最新一条 balance === member.points。
const POINT_RECORDS = Object.freeze({
  M1001: Object.freeze([
    Object.freeze({ id: 'P1001-4', time: '2025-12-01 10:20', type: '消费返积分', delta: 300, balance: 1280, remark: '门店消费 ¥300' }),
    Object.freeze({ id: 'P1001-3', time: '2025-11-18 15:05', type: '积分抵现', delta: -200, balance: 980, remark: '订单抵现 ¥2' }),
    Object.freeze({ id: 'P1001-2', time: '2025-11-02 09:40', type: '消费返积分', delta: 500, balance: 1180, remark: '门店消费 ¥500' }),
    Object.freeze({ id: 'P1001-1', time: '2025-10-10 14:00', type: '活动奖励', delta: 500, balance: 680, remark: '新人礼包' }),
    Object.freeze({ id: 'P1001-0', time: '2025-09-01 09:00', type: '开卡奖励', delta: 180, balance: 180, remark: '开卡赠送' })
  ]),
  M1002: Object.freeze([
    Object.freeze({ id: 'P1002-1', time: '2025-09-12 11:00', type: '积分兑换', delta: -100, balance: 0, remark: '兑换优惠券' }),
    Object.freeze({ id: 'P1002-0', time: '2025-08-05 10:00', type: '注册奖励', delta: 100, balance: 100, remark: '完善资料' })
  ]),
  M1003: Object.freeze([
    Object.freeze({ id: 'P1003-2', time: '2025-04-10 16:30', type: '退款回补', delta: 80, balance: -120, remark: '售后退款' }),
    Object.freeze({ id: 'P1003-1', time: '2025-03-05 12:15', type: '违约扣减', delta: -300, balance: -200, remark: '取消预订扣减' }),
    Object.freeze({ id: 'P1003-0', time: '2025-02-01 09:00', type: '消费返积分', delta: 100, balance: 100, remark: '门店消费 ¥100' })
  ]),
  M1004: Object.freeze([
    Object.freeze({ id: 'P1004-1', time: '2025-08-21 18:45', type: '积分抵现', delta: -40, balance: 460, remark: '订单抵现 ¥0.4' }),
    Object.freeze({ id: 'P1004-0', time: '2025-06-02 10:05', type: '消费返积分', delta: 500, balance: 500, remark: '门店消费 ¥500' })
  ]),
  M1005: Object.freeze([
    Object.freeze({ id: 'P1005-1', time: '2025-12-03 20:00', type: '积分抵现', delta: -25, balance: 75, remark: '订单抵现 ¥0.25' }),
    Object.freeze({ id: 'P1005-0', time: '2025-09-15 10:30', type: '消费返积分', delta: 100, balance: 100, remark: '门店消费 ¥100' })
  ]),
  M1006: Object.freeze([
    Object.freeze({ id: 'P1006-1', time: '2025-12-10 09:15', type: '违约扣减', delta: -25, balance: -5, remark: '逾期取消扣减' }),
    Object.freeze({ id: 'P1006-0', time: '2025-11-30 14:20', type: '注册奖励', delta: 20, balance: 20, remark: '完成注册' })
  ])
});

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

function getPointRecords(memberId) {
  if (typeof memberId !== 'string' || !POINT_RECORDS[memberId]) {
    return [];
  }
  return clone(POINT_RECORDS[memberId]).sort(function (a, b) {
    return a.time < b.time ? 1 : (a.time > b.time ? -1 : 0);
  });
}

module.exports = {
  getMembers: getMembers,
  getMemberById: getMemberById,
  getPointRecords: getPointRecords
};
