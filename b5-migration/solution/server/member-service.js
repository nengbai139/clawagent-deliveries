'use strict';

const { migrateUp, migrationStatus } = require('../migrations/run');

const TIER_CODES = Object.freeze({
  bronze: 'BRONZE',
  silver: 'SILVER',
  gold: 'GOLD',
  platinum: 'PLATINUM',
});

const STATUS_CODES = Object.freeze({
  active: 'ACTIVE',
  paused: 'PAUSED',
  cancelled: 'CANCELLED',
});

const PROJECTION_FIELDS = ['id', 'memberNo', 'name', 'tier', 'status', 'joinedAt', 'email', 'remark'];

class ServiceError extends Error {
  constructor(status, code, message) {
    super(message);
    this.name = 'ServiceError';
    this.status = status;
    this.code = code;
  }
}

function legacyListMembers(db) {
  return db
    .prepare(
      `SELECT id, member_no AS memberNo, name, tier, status,
              joined_at AS joinedAt, email, remark
       FROM members
       ORDER BY id`
    )
    .all();
}

function migratedSelectSql(where) {
  return `
    SELECT m.id,
           m.member_no AS memberNo,
           m.name,
           t.legacy_tier AS tier,
           s.legacy_status AS status,
           m.joined_at AS joinedAt,
           t.snapshot_email AS email,
           t.snapshot_remark AS remark,
           t.tier_code AS tierCode,
           s.status_code AS statusCode,
           t.legacy_tier AS legacyTier,
           s.legacy_status AS legacyStatus,
           t.migrated_at AS tierMigratedAt,
           s.migrated_at AS statusMigratedAt
    FROM members m
    INNER JOIN membership_tier t ON t.member_id = m.id
    INNER JOIN membership_status s ON s.member_id = m.id
    ${where || ''}
  `;
}

function listMigratedMembers(db) {
  return db.prepare(`${migratedSelectSql('')} ORDER BY m.id`).all();
}

function getMigratedMember(db, id) {
  return db.prepare(migratedSelectSql('WHERE m.id = ?')).get(id);
}

function countLegacyMembers(db) {
  return db.prepare('SELECT COUNT(*) AS count FROM members').get().count;
}

function pickProjection(row) {
  const out = {};
  for (const field of PROJECTION_FIELDS) out[field] = row[field];
  return out;
}

function migrationTablesExist(db) {
  const row = db
    .prepare(
      `SELECT COUNT(*) AS count
       FROM sqlite_master
       WHERE type = 'table' AND name IN ('membership_tier', 'membership_status')`
    )
    .get();
  return row.count === 2;
}

function compareBeforeAfter(db) {
  const before = legacyListMembers(db);
  const after = (migrationTablesExist(db) ? listMigratedMembers(db) : []).map(pickProjection);
  const afterById = new Map(after.map((row) => [row.id, row]));
  const mismatches = [];
  let matchedRows = 0;

  for (const beforeRow of before) {
    const afterRow = afterById.get(beforeRow.id);
    if (!afterRow) {
      mismatches.push({ id: beforeRow.id, reason: 'missing_in_migrated_view' });
      continue;
    }
    const differingFields = PROJECTION_FIELDS.filter(
      (field) => beforeRow[field] !== afterRow[field]
    );
    if (differingFields.length === 0) {
      matchedRows += 1;
    } else {
      mismatches.push({ id: beforeRow.id, differingFields });
    }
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
    threshold: 1,
    mismatches,
  };
}

function normalizeRequiredString(value, field) {
  if (typeof value !== 'string') {
    throw new ServiceError(400, 'invalid_field', `${field} 必填且必须是字符串`);
  }
  const trimmed = value.trim();
  if (!trimmed) {
    throw new ServiceError(400, 'invalid_field', `${field} 不能为空`);
  }
  return trimmed;
}

function normalizeOptionalString(value, field, maxLength) {
  if (value === undefined || value === null) return null;
  if (typeof value !== 'string') {
    throw new ServiceError(400, 'invalid_field', `${field} 必须是字符串或 null`);
  }
  const trimmed = value.trim();
  if (!trimmed) return null;
  if (trimmed.length > maxLength) {
    throw new ServiceError(400, 'invalid_field', `${field} 长度不能超过 ${maxLength}`);
  }
  return trimmed;
}

function isValidDateString(value) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const parsed = new Date(`${value}T00:00:00.000Z`);
  if (Number.isNaN(parsed.getTime())) return false;
  return parsed.toISOString().slice(0, 10) === value;
}

function validateCreatePayload(payload) {
  if (!payload || typeof payload !== 'object' || Array.isArray(payload)) {
    throw new ServiceError(400, 'invalid_body', '请求体必须是 JSON 对象');
  }
  const memberNo = normalizeRequiredString(payload.memberNo, 'memberNo');
  const name = normalizeRequiredString(payload.name, 'name');
  const tierRaw = normalizeRequiredString(payload.tier, 'tier').toLowerCase();
  if (!Object.prototype.hasOwnProperty.call(TIER_CODES, tierRaw)) {
    throw new ServiceError(400, 'invalid_tier', `tier 必须是 ${Object.keys(TIER_CODES).join('/')}`);
  }
  const statusRaw = normalizeRequiredString(payload.status, 'status').toLowerCase();
  if (!Object.prototype.hasOwnProperty.call(STATUS_CODES, statusRaw)) {
    throw new ServiceError(
      400,
      'invalid_status',
      `status 必须是 ${Object.keys(STATUS_CODES).join('/')}`
    );
  }
  const joinedAt = normalizeRequiredString(payload.joinedAt, 'joinedAt');
  if (!isValidDateString(joinedAt)) {
    throw new ServiceError(400, 'invalid_joined_at', 'joinedAt 必须是 YYYY-MM-DD 的有效日期');
  }
  const email = normalizeOptionalString(payload.email, 'email', 254);
  if (email !== null && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
    throw new ServiceError(400, 'invalid_email', 'email 格式不正确');
  }
  const remark = normalizeOptionalString(payload.remark, 'remark', 500);
  return {
    memberNo,
    name,
    tier: tierRaw,
    status: statusRaw,
    joinedAt,
    email,
    remark,
  };
}

function createMember(db, payload) {
  const data = validateCreatePayload(payload);
  const now = new Date().toISOString();

  const insertMember = db.prepare(
    `INSERT INTO members (member_no, name, tier, status, joined_at, email, remark)
     VALUES (@memberNo, @name, @tier, @status, @joinedAt, @email, @remark)`
  );
  const insertTier = db.prepare(
    `INSERT INTO membership_tier
       (member_id, tier_code, legacy_tier, snapshot_email, snapshot_remark, snapshot_joined_at, migrated_at)
     VALUES (@memberId, @tierCode, @legacyTier, @email, @remark, @joinedAt, @migratedAt)`
  );
  const insertStatus = db.prepare(
    `INSERT INTO membership_status
       (member_id, status_code, legacy_status, snapshot_email, snapshot_remark, snapshot_joined_at, migrated_at)
     VALUES (@memberId, @statusCode, @legacyStatus, @email, @remark, @joinedAt, @migratedAt)`
  );

  const insertAll = db.transaction(() => {
    const info = insertMember.run(data);
    const memberId = Number(info.lastInsertRowid);
    insertTier.run({
      memberId,
      tierCode: TIER_CODES[data.tier],
      legacyTier: data.tier,
      email: data.email,
      remark: data.remark,
      joinedAt: data.joinedAt,
      migratedAt: now,
    });
    insertStatus.run({
      memberId,
      statusCode: STATUS_CODES[data.status],
      legacyStatus: data.status,
      email: data.email,
      remark: data.remark,
      joinedAt: data.joinedAt,
      migratedAt: now,
    });
    return memberId;
  });

  let memberId;
  try {
    memberId = insertAll.immediate();
  } catch (err) {
    if (String(err.code || '').startsWith('SQLITE_CONSTRAINT') && /member_no/.test(err.message)) {
      throw new ServiceError(409, 'member_no_exists', `memberNo 已存在：${data.memberNo}`);
    }
    throw err;
  }
  return getMigratedMember(db, memberId);
}

function runMigration(db, migrationsDir) {
  const status = migrateUp(db, migrationsDir);
  return { ...status, compare: compareBeforeAfter(db) };
}

module.exports = {
  TIER_CODES,
  STATUS_CODES,
  PROJECTION_FIELDS,
  ServiceError,
  legacyListMembers,
  listMigratedMembers,
  getMigratedMember,
  countLegacyMembers,
  compareBeforeAfter,
  migrationTablesExist,
  validateCreatePayload,
  createMember,
  runMigration,
  migrationStatus,
};
