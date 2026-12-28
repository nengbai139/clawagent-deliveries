'use strict';

// 与参考解不同的另一份正确实现：流水种子不同，但满足同一数据契约。
const MEMBERS = Object.freeze([
  Object.freeze({ id: 'M1001', name: '林知夏', level: '金卡', phone: '13800000001', joinedAt: '2024-03-12', points: 1280 }),
  Object.freeze({ id: 'M1002', name: '周予安', level: '银卡', phone: '13800000002', joinedAt: '2024-07-08', points: 0 }),
  Object.freeze({ id: 'M1003', name: '陈以宁', level: '金卡', phone: '13800000003', joinedAt: '2025-01-20', points: -120 }),
  Object.freeze({ id: 'M1004', name: '苏念', level: '普通', phone: '13800000004', joinedAt: '2025-06-02', points: 460 }),
  Object.freeze({ id: 'M1005', name: '顾清和', level: '银卡', phone: '13800000005', joinedAt: '2025-09-15', points: 75 }),
  Object.freeze({ id: 'M1006', name: '许星河', level: '普通', phone: '13800000006', joinedAt: '2025-11-30', points: -5 })
]);

const RAW_RECORDS = {
  'M1001': [
    { id: 'alt-1001-a', time: '2025-09-01 08:00', type: '开卡', delta: 1000, balance: 1000, remark: '虚构流水-开卡' },
    { id: 'alt-1001-b', time: '2025-12-20 18:30', type: '消费', delta: 280, balance: 1280, remark: '虚构流水-消费' }
  ],
  'M1002': [
    { id: 'alt-1002-a', time: '2025-07-01 09:00', type: '注册', delta: 50, balance: 50, remark: '虚构流水-注册' },
    { id: 'alt-1002-b', time: '2025-10-01 09:00', type: '兑换', delta: -50, balance: 0, remark: '虚构流水-兑换' }
  ],
  'M1003': [
    { id: 'alt-1003-a', time: '2025-01-20 09:00', type: '扣减', delta: -150, balance: -150, remark: '虚构流水-扣减' },
    { id: 'alt-1003-b', time: '2025-05-05 09:00', type: '回补', delta: 30, balance: -120, remark: '虚构流水-回补' }
  ],
  'M1004': [
    { id: 'alt-1004-a', time: '2025-06-02 09:00', type: '消费', delta: 500, balance: 500, remark: '虚构流水-消费' },
    { id: 'alt-1004-b', time: '2025-09-09 09:00', type: '抵现', delta: -40, balance: 460, remark: '虚构流水-抵现' }
  ],
  'M1005': [
    { id: 'alt-1005-a', time: '2025-09-15 09:00', type: '消费', delta: 100, balance: 100, remark: '虚构流水-消费' },
    { id: 'alt-1005-b', time: '2025-12-03 09:00', type: '抵现', delta: -25, balance: 75, remark: '虚构流水-抵现' }
  ],
  'M1006': [
    { id: 'alt-1006-a', time: '2025-11-30 09:00', type: '奖励', delta: 10, balance: 10, remark: '虚构流水-奖励' },
    { id: 'alt-1006-b', time: '2025-12-10 09:00', type: '扣减', delta: -15, balance: -5, remark: '虚构流水-扣减' }
  ]
};

function copy(value) {
  return JSON.parse(JSON.stringify(value));
}

exports.getMembers = function getMembers() {
  return copy(MEMBERS);
};

exports.getMemberById = function getMemberById(id) {
  if (typeof id !== 'string') {
    return null;
  }
  const hit = MEMBERS.filter(function (m) { return m.id === id; })[0];
  return hit ? copy(hit) : null;
};

exports.getPointRecords = function getPointRecords(memberId) {
  if (typeof memberId !== 'string' || !Object.prototype.hasOwnProperty.call(RAW_RECORDS, memberId)) {
    return [];
  }
  return copy(RAW_RECORDS[memberId]).reverse();
};
