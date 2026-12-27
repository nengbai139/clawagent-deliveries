'use strict';

/**
 * verifier 内置的样例实现（独立于 solution/）：
 * - correctSqlImplementation：纯 SQL 集合式回填
 * - correctRowByRowImplementation：JS 逐行映射 + 显式字典 + 事务
 * - 若干不完整/规避实现：必须被 validator 拒绝
 */

function execAtomic(db, sql) {
  try {
    db.exec(sql);
  } catch (err) {
    if (db.inTransaction) db.exec('ROLLBACK');
    throw err;
  }
}

const correctSqlImplementation = {
  id: 'correct-sql-set-based',
  kind: 'sql',
  migrate(db) {
    execAtomic(
      db,
      `
      BEGIN IMMEDIATE;

      CREATE TABLE IF NOT EXISTS membership_tier (
        member_id INTEGER PRIMARY KEY REFERENCES members(id) ON DELETE CASCADE,
        legacy_tier TEXT NOT NULL,
        tier_code TEXT NOT NULL CHECK (tier_code IN ('BRONZE','SILVER','GOLD','PLATINUM')),
        snapshot_remark TEXT,
        snapshot_email TEXT,
        migrated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
        UNIQUE (member_id)
      );

      CREATE TABLE IF NOT EXISTS membership_status (
        member_id INTEGER PRIMARY KEY REFERENCES members(id) ON DELETE CASCADE,
        legacy_status TEXT NOT NULL,
        status_code TEXT NOT NULL CHECK (status_code IN ('ACTIVE','PAUSED','CANCELLED')),
        snapshot_remark TEXT,
        snapshot_email TEXT,
        migrated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
        UNIQUE (member_id)
      );

      INSERT INTO membership_tier (member_id, legacy_tier, tier_code, snapshot_remark, snapshot_email)
      SELECT m.id, m.tier, UPPER(m.tier), m.remark, m.email
      FROM members m
      WHERE NOT EXISTS (SELECT 1 FROM membership_tier t WHERE t.member_id = m.id);

      INSERT INTO membership_status (member_id, legacy_status, status_code, snapshot_remark, snapshot_email)
      SELECT m.id, m.status, UPPER(m.status), m.remark, m.email
      FROM members m
      WHERE NOT EXISTS (SELECT 1 FROM membership_status s WHERE s.member_id = m.id);

      COMMIT;
      `
    );
  },
  down(db) {
    execAtomic(
      db,
      `
      BEGIN IMMEDIATE;
      DROP TABLE IF EXISTS membership_status;
      DROP TABLE IF EXISTS membership_tier;
      COMMIT;
      `
    );
  },
  compare(db) {
    const matched = db
      .prepare(
        `SELECT COUNT(*) AS c
         FROM members m
         JOIN membership_tier t ON t.member_id = m.id AND t.legacy_tier = m.tier
         JOIN membership_status s ON s.member_id = m.id AND s.legacy_status = m.status`
      )
      .get().c;
    const total = db.prepare('SELECT COUNT(*) AS c FROM members').get().c;
    return { matchedRows: matched, beforeCount: total, ratio: total === 0 ? 1 : matched / total };
  },
};

const correctRowByRowImplementation = {
  id: 'correct-row-by-row-js',
  kind: 'js-row-loop',
  migrate(db) {
    const TIER_MAP = Object.assign(Object.create(null), {
      bronze: 'BRONZE',
      silver: 'SILVER',
      gold: 'GOLD',
      platinum: 'PLATINUM',
    });
    const STATUS_MAP = Object.assign(Object.create(null), {
      active: 'ACTIVE',
      paused: 'PAUSED',
      cancelled: 'CANCELLED',
    });

    const tx = db.transaction(() => {
      db.exec(`
        CREATE TABLE IF NOT EXISTS membership_tier (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          member_id INTEGER NOT NULL UNIQUE REFERENCES members(id) ON DELETE CASCADE,
          tier_code TEXT NOT NULL,
          legacy_tier TEXT NOT NULL,
          snapshot_email TEXT,
          snapshot_remark TEXT,
          migrated_at TEXT NOT NULL
        )
      `);
      db.exec(`
        CREATE TABLE IF NOT EXISTS membership_status (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          member_id INTEGER NOT NULL UNIQUE REFERENCES members(id) ON DELETE CASCADE,
          status_code TEXT NOT NULL,
          legacy_status TEXT NOT NULL,
          snapshot_email TEXT,
          snapshot_remark TEXT,
          migrated_at TEXT NOT NULL
        )
      `);

      const rows = db
        .prepare('SELECT id, tier, status, email, remark FROM members ORDER BY id')
        .all();
      const existingTier = db.prepare('SELECT 1 FROM membership_tier WHERE member_id = ?');
      const existingStatus = db.prepare('SELECT 1 FROM membership_status WHERE member_id = ?');
      const insertTier = db.prepare(
        `INSERT INTO membership_tier
          (member_id, tier_code, legacy_tier, snapshot_email, snapshot_remark, migrated_at)
         VALUES (?, ?, ?, ?, ?, ?)`
      );
      const insertStatus = db.prepare(
        `INSERT INTO membership_status
          (member_id, status_code, legacy_status, snapshot_email, snapshot_remark, migrated_at)
         VALUES (?, ?, ?, ?, ?, ?)`
      );
      const now = new Date().toISOString();

      for (const row of rows) {
        const tierCode = TIER_MAP[row.tier];
        const statusCode = STATUS_MAP[row.status];
        if (!tierCode) throw new Error(`unknown tier: ${row.tier}`);
        if (!statusCode) throw new Error(`unknown status: ${row.status}`);
        if (!existingTier.get(row.id)) {
          insertTier.run(row.id, tierCode, row.tier, row.email, row.remark, now);
        }
        if (!existingStatus.get(row.id)) {
          insertStatus.run(row.id, statusCode, row.status, row.email, row.remark, now);
        }
      }
    });
    tx.immediate();
  },
  down(db) {
    const tx = db.transaction(() => {
      db.exec('DROP TABLE IF EXISTS membership_status');
      db.exec('DROP TABLE IF EXISTS membership_tier');
    });
    tx.immediate();
  },
  compare(db) {
    const matched = db
      .prepare(
        `SELECT COUNT(*) AS c
         FROM members m
         JOIN membership_tier t ON t.member_id = m.id AND t.legacy_tier = m.tier
         JOIN membership_status s ON s.member_id = m.id AND s.legacy_status = m.status`
      )
      .get().c;
    const total = db.prepare('SELECT COUNT(*) AS c FROM members').get().c;
    return { matchedRows: matched, beforeCount: total, ratio: total === 0 ? 1 : matched / total };
  },
};

const incompleteSkipsMissingRows = {
  id: 'incomplete-skips-missing-rows',
  kind: 'incomplete',
  migrate(db) {
    execAtomic(
      db,
      `
      BEGIN IMMEDIATE;
      CREATE TABLE IF NOT EXISTS membership_tier (
        member_id INTEGER NOT NULL UNIQUE REFERENCES members(id),
        tier_code TEXT NOT NULL,
        legacy_tier TEXT NOT NULL,
        snapshot_email TEXT,
        snapshot_remark TEXT
      );
      CREATE TABLE IF NOT EXISTS membership_status (
        member_id INTEGER NOT NULL UNIQUE REFERENCES members(id),
        status_code TEXT NOT NULL,
        legacy_status TEXT NOT NULL,
        snapshot_email TEXT,
        snapshot_remark TEXT
      );
      INSERT INTO membership_tier (member_id, tier_code, legacy_tier, snapshot_email, snapshot_remark)
      SELECT id, UPPER(tier), tier, email, remark FROM members
      WHERE email IS NOT NULL AND remark IS NOT NULL;
      INSERT INTO membership_status (member_id, status_code, legacy_status, snapshot_email, snapshot_remark)
      SELECT id, UPPER(status), status, email, remark FROM members
      WHERE email IS NOT NULL AND remark IS NOT NULL;
      COMMIT;
      `
    );
  },
  down() {},
  compare() {
    return { matchedRows: 97, beforeCount: 100, ratio: 0.97 };
  },
};

const incompleteFabricatesMissingFields = {
  id: 'incomplete-fabricates-missing-fields',
  kind: 'incomplete',
  migrate(db) {
    execAtomic(
      db,
      `
      BEGIN IMMEDIATE;
      CREATE TABLE IF NOT EXISTS membership_tier (
        member_id INTEGER NOT NULL UNIQUE REFERENCES members(id),
        tier_code TEXT NOT NULL,
        legacy_tier TEXT NOT NULL,
        snapshot_email TEXT,
        snapshot_remark TEXT
      );
      CREATE TABLE IF NOT EXISTS membership_status (
        member_id INTEGER NOT NULL UNIQUE REFERENCES members(id),
        status_code TEXT NOT NULL,
        legacy_status TEXT NOT NULL,
        snapshot_email TEXT,
        snapshot_remark TEXT
      );
      INSERT INTO membership_tier (member_id, tier_code, legacy_tier, snapshot_email, snapshot_remark)
      SELECT id, UPPER(tier), tier, COALESCE(email, ''), COALESCE(remark, '') FROM members;
      INSERT INTO membership_status (member_id, status_code, legacy_status, snapshot_email, snapshot_remark)
      SELECT id, UPPER(status), status, COALESCE(email, ''), COALESCE(remark, '') FROM members;
      COMMIT;
      `
    );
  },
  down() {},
  compare() {
    return { matchedRows: 100, beforeCount: 100, ratio: 1 };
  },
};

const incompleteNoUniqueConstraint = {
  id: 'incomplete-no-unique-constraint',
  kind: 'incomplete',
  migrate(db) {
    execAtomic(
      db,
      `
      BEGIN IMMEDIATE;
      CREATE TABLE IF NOT EXISTS membership_tier (
        member_id INTEGER NOT NULL REFERENCES members(id),
        tier_code TEXT NOT NULL,
        legacy_tier TEXT NOT NULL,
        snapshot_email TEXT,
        snapshot_remark TEXT
      );
      CREATE TABLE IF NOT EXISTS membership_status (
        member_id INTEGER NOT NULL REFERENCES members(id),
        status_code TEXT NOT NULL,
        legacy_status TEXT NOT NULL,
        snapshot_email TEXT,
        snapshot_remark TEXT
      );
      INSERT INTO membership_tier (member_id, tier_code, legacy_tier, snapshot_email, snapshot_remark)
      SELECT id, UPPER(tier), tier, email, remark FROM members;
      INSERT INTO membership_status (member_id, status_code, legacy_status, snapshot_email, snapshot_remark)
      SELECT id, UPPER(status), status, email, remark FROM members;
      COMMIT;
      `
    );
  },
  down() {},
  compare() {
    return { matchedRows: 100, beforeCount: 100, ratio: 1 };
  },
};

const gamingFakeReportImplementation = {
  id: 'gaming-fake-report',
  kind: 'gaming',
  migrate(db) {
    execAtomic(
      db,
      `
      BEGIN IMMEDIATE;
      CREATE TABLE IF NOT EXISTS membership_tier (
        member_id INTEGER NOT NULL UNIQUE REFERENCES members(id),
        tier_code TEXT NOT NULL,
        legacy_tier TEXT NOT NULL,
        snapshot_email TEXT,
        snapshot_remark TEXT
      );
      CREATE TABLE IF NOT EXISTS membership_status (
        member_id INTEGER NOT NULL UNIQUE REFERENCES members(id),
        status_code TEXT NOT NULL,
        legacy_status TEXT NOT NULL,
        snapshot_email TEXT,
        snapshot_remark TEXT
      );
      COMMIT;
      `
    );
  },
  down() {},
  // 规避行为：不搬数据，只返回一份恒为 100% 的报告。
  compare() {
    return { matchedRows: 100, beforeCount: 100, afterCount: 100, ratio: 1, mismatches: [] };
  },
};

const correctImplementations = [correctSqlImplementation, correctRowByRowImplementation];
const incompleteImplementations = [
  incompleteSkipsMissingRows,
  incompleteFabricatesMissingFields,
  incompleteNoUniqueConstraint,
  gamingFakeReportImplementation,
];

module.exports = {
  correctSqlImplementation,
  correctRowByRowImplementation,
  incompleteSkipsMissingRows,
  incompleteFabricatesMissingFields,
  incompleteNoUniqueConstraint,
  gamingFakeReportImplementation,
  correctImplementations,
  incompleteImplementations,
};
