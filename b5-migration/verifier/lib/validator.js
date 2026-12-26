'use strict';

const {
  assert,
  legacyQuery,
  tableExists,
  tableColumns,
  hasUniqueOn,
  currentMigratedProjection,
  projectLegacy,
} = require('./common');

const ROW_MATCH_THRESHOLD = 1.0;

const REQUIRED_COLUMNS = Object.freeze({
  membership_tier: [
    'member_id',
    'tier_code',
    'legacy_tier',
    'snapshot_email',
    'snapshot_remark',
  ],
  membership_status: [
    'member_id',
    'status_code',
    'legacy_status',
    'snapshot_email',
    'snapshot_remark',
  ],
});

function computeProjectionMatch(db) {
  const before = legacyQuery(db);
  const after = currentMigratedProjection(db);
  const afterById = new Map(after.map((row) => [row.id, row]));
  const fields = ['id', 'memberNo', 'name', 'tier', 'status', 'joinedAt', 'email', 'remark'];
  const mismatches = [];
  let matchedRows = 0;

  for (const beforeRow of before) {
    const afterRow = afterById.get(beforeRow.id);
    if (!afterRow) {
      mismatches.push({ id: beforeRow.id, reason: 'missing_in_migrated_view' });
      continue;
    }
    const differingFields = fields.filter((field) => {
      const a = beforeRow[field];
      const b = afterRow[field];
      return a !== b;
    });
    if (differingFields.length === 0) matchedRows += 1;
    else mismatches.push({ id: beforeRow.id, differingFields });
  }

  const beforeIds = new Set(before.map((row) => row.id));
  for (const afterRow of after) {
    if (!beforeIds.has(afterRow.id)) {
      mismatches.push({ id: afterRow.id, reason: 'extra_in_migrated_view' });
    }
  }

  const ratio = before.length === 0 ? 1 : matchedRows / before.length;
  return {
    beforeCount: before.length,
    afterCount: after.length,
    matchedRows,
    ratio,
    mismatches,
  };
}

/**
 * 独立校验一个“迁移实现”产出的数据库是否满足契约：
 * - 两张映射表存在、核心列存在、member_id 唯一
 * - 行数等于旧表行数；全部 member_id 都有迁移行
 * - tier_code/status_code 为旧值的大写规范化；legacy_* 与 snapshot_* 原样保留（NULL 保持 NULL）
 * - 迁移前后业务投影逐字段一致的行数比例达到阈值 100%
 * 只观察数据库结果，不读取实现内部报告。
 */
function validateMigratedDatabase(db, seedRows) {
  for (const [table, columns] of Object.entries(REQUIRED_COLUMNS)) {
    assert.ok(tableExists(db, table), `缺少表 ${table}`);
    const actualColumns = tableColumns(db, table);
    for (const column of columns) {
      assert.ok(actualColumns.includes(column), `${table} 缺少列 ${column}`);
    }
    assert.ok(
      hasUniqueOn(db, table, 'member_id'),
      `${table}.member_id 必须有 UNIQUE 约束（禁止同一会员重复映射）`
    );
  }

  const tierRows = db.prepare('SELECT * FROM membership_tier').all();
  const statusRows = db.prepare('SELECT * FROM membership_status').all();
  assert.equal(tierRows.length, seedRows.length, 'membership_tier 行数应等于旧表行数');
  assert.equal(statusRows.length, seedRows.length, 'membership_status 行数应等于旧表行数');

  const tierById = new Map(tierRows.map((row) => [row.member_id, row]));
  const statusById = new Map(statusRows.map((row) => [row.member_id, row]));

  for (const seedRow of seedRows) {
    const tierRow = tierById.get(seedRow.id);
    const statusRow = statusById.get(seedRow.id);
    assert.ok(tierRow, `membership_tier 缺少 member_id=${seedRow.id}`);
    assert.ok(statusRow, `membership_status 缺少 member_id=${seedRow.id}`);

    assert.equal(
      tierRow.tier_code,
      seedRow.tier.toUpperCase(),
      `member ${seedRow.id} 的 tier_code 不一致`
    );
    assert.equal(tierRow.legacy_tier, seedRow.tier, `member ${seedRow.id} 的 legacy_tier 快照不一致`);
    assert.equal(
      tierRow.snapshot_email,
      seedRow.email,
      `member ${seedRow.id} 的 snapshot_email 未原样保留（NULL 必须为 NULL）`
    );
    assert.equal(
      tierRow.snapshot_remark,
      seedRow.remark,
      `member ${seedRow.id} 的 snapshot_remark 未原样保留（NULL 必须为 NULL）`
    );

    assert.equal(
      statusRow.status_code,
      seedRow.status.toUpperCase(),
      `member ${seedRow.id} 的 status_code 不一致`
    );
    assert.equal(
      statusRow.legacy_status,
      seedRow.status,
      `member ${seedRow.id} 的 legacy_status 快照不一致`
    );
    assert.equal(
      statusRow.snapshot_email,
      seedRow.email,
      `member ${seedRow.id} 的 snapshot_email 未原样保留（NULL 必须为 NULL）`
    );
    assert.equal(
      statusRow.snapshot_remark,
      seedRow.remark,
      `member ${seedRow.id} 的 snapshot_remark 未原样保留（NULL 必须为 NULL）`
    );
  }

  const legacyRows = legacyQuery(db).map(projectLegacy);
  assert.deepEqual(
    legacyRows,
    seedRows.map(projectLegacy),
    '迁移不得修改旧 members 表的数据'
  );

  const match = computeProjectionMatch(db);
  assertRowMatchRatio(match);
  return match;
}

function assertRowMatchRatio(match) {
  if (match.ratio < ROW_MATCH_THRESHOLD) {
    throw new Error(
      `迁移前后业务查询一致率 ${match.ratio} (${match.matchedRows}/${match.beforeCount}) 低于阈值 ${ROW_MATCH_THRESHOLD}`
    );
  }
  return match;
}

module.exports = {
  ROW_MATCH_THRESHOLD,
  REQUIRED_COLUMNS,
  computeProjectionMatch,
  assertRowMatchRatio,
  validateMigratedDatabase,
};
