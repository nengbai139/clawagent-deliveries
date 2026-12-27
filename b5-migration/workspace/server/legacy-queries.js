'use strict';

/**
 * 旧实现里的业务查询：直接读取 members 表的 tier / status / joined_at。
 * 迁移后必须继续返回同样的字段与同样的行。
 */

const LIST_MEMBERS_SQL = `
  SELECT id,
         member_no AS memberNo,
         name,
         tier,
         status,
         joined_at AS joinedAt,
         email,
         remark
  FROM members
  ORDER BY id
`;

function listMembers(db) {
  return db.prepare(LIST_MEMBERS_SQL).all();
}

function getMember(db, id) {
  return db
    .prepare(`${LIST_MEMBERS_SQL.replace('ORDER BY id', 'WHERE id = ?')}`)
    .get(id);
}

function countMembers(db) {
  return db.prepare('SELECT COUNT(*) AS count FROM members').get().count;
}

module.exports = { LIST_MEMBERS_SQL, listMembers, getMember, countMembers };
