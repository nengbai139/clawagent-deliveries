'use strict';

// 旧版数据访问层：全量读写、无分页、无唯一约束、无事务/行锁、硬删除。
// 这些缺陷是本题要复现和重构的故障基线，故意保留在初始 workspace 中。
const seed = require('../../data/members.json');

let members = seed.map((item) => ({ ...item }));

function getMembers(options) {
  // 故意忽略 options.page / options.pageSize：永远返回全量集合。
  void options;
  return members.map((item) => ({ ...item }));
}

function addMember(input) {
  const now = new Date().toISOString();
  const row = {
    memberCode: input && input.memberCode ? input.memberCode : '',
    name: input && input.name ? input.name : '',
    level: input && input.level ? input.level : 'bronze',
    status: input && input.status ? input.status : 'active',
    createdAt: (input && input.createdAt) || now,
    updatedAt: now,
  };
  // 故意不检查 memberCode 唯一约束，也不加锁。
  members.push(row);
  return { ...row };
}

function deleteMember(memberCode) {
  const before = members.length;
  // 故意做硬删除，而不是软删除（不保留 status='deleted' 与 deletedAt）。
  members = members.filter((item) => item.memberCode !== memberCode);
  return members.length !== before;
}

function reset() {
  members = seed.map((item) => ({ ...item }));
}

module.exports = { getMembers, addMember, deleteMember, reset };
