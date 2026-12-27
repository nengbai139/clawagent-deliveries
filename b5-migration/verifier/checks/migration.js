'use strict';

const path = require('node:path');
const { execFileSync, spawn } = require('node:child_process');
const {
  B5_ROOT,
  assert,
  loadSeedRows,
  readText,
  makeTempDir,
  removeTempDir,
  openDb,
  insertMembers,
  seedLegacyDatabase,
  createUncheckedLegacyDatabase,
  legacyQuery,
  tableExists,
  hasUniqueOn,
  runUpSql,
  runDownSql,
  projectLegacy,
} = require('../lib/common');
const { validateMigratedDatabase, computeProjectionMatch } = require('../lib/validator');
const { migrateUp } = require('../../solution/migrations/run');

const CLI = path.join(B5_ROOT, 'solution', 'migrations', 'run.js');

function runCli(args) {
  const stdout = execFileSync(process.execPath, [CLI, ...args], {
    encoding: 'utf8',
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  return JSON.parse(stdout);
}

function spawnCli(args) {
  return new Promise((resolve) => {
    const child = spawn(process.execPath, [CLI, ...args], {
      stdio: ['ignore', 'pipe', 'pipe'],
    });
    let stdout = '';
    let stderr = '';
    child.stdout.on('data', (chunk) => {
      stdout += chunk.toString();
    });
    child.stderr.on('data', (chunk) => {
      stderr += chunk.toString();
    });
    child.on('close', (code) => resolve({ code, stdout, stderr }));
  });
}

async function migration_up_on_empty_database_is_idempotent() {
  const dir = makeTempDir('b5-migration-empty-');
  const dbPath = path.join(dir, 'empty.db');
  const db = openDb(dbPath);
  try {
    db.exec(readText('seed/legacy_schema.sql'));
    assert.equal(db.prepare('SELECT COUNT(*) AS c FROM members').get().c, 0);

    runUpSql(db);
    assert.equal(tableExists(db, 'membership_tier'), true);
    assert.equal(tableExists(db, 'membership_status'), true);
    assert.ok(hasUniqueOn(db, 'membership_tier', 'member_id'));
    assert.ok(hasUniqueOn(db, 'membership_status', 'member_id'));
    assert.equal(db.prepare('SELECT COUNT(*) AS c FROM membership_tier').get().c, 0);
    assert.equal(db.prepare('SELECT COUNT(*) AS c FROM membership_status').get().c, 0);

    runUpSql(db);
    assert.equal(db.prepare('SELECT COUNT(*) AS c FROM membership_tier').get().c, 0);
    assert.equal(db.prepare('SELECT COUNT(*) AS c FROM membership_status').get().c, 0);

    const seedRows = loadSeedRows();
    const sample = [seedRows[0], seedRows[6], seedRows[41]];
    insertMembers(db, sample);

    runUpSql(db);
    assert.equal(db.prepare('SELECT COUNT(*) AS c FROM membership_tier').get().c, 3);
    assert.equal(db.prepare('SELECT COUNT(*) AS c FROM membership_status').get().c, 3);
    const missingRow = db
      .prepare('SELECT * FROM membership_tier WHERE member_id = ?')
      .get(sample[1].id);
    assert.equal(missingRow.snapshot_email, null);
    assert.equal(missingRow.snapshot_remark, null);
    assert.equal(missingRow.legacy_tier, sample[1].tier);
    assert.equal(missingRow.tier_code, sample[1].tier.toUpperCase());

    runUpSql(db);
    assert.equal(db.prepare('SELECT COUNT(*) AS c FROM membership_tier').get().c, 3);
    assert.equal(db.prepare('SELECT COUNT(*) AS c FROM membership_status').get().c, 3);

    runDownSql(db);
    assert.equal(tableExists(db, 'membership_tier'), false);
    assert.equal(tableExists(db, 'membership_status'), false);
    assert.equal(legacyQuery(db).length, 3);

    runUpSql(db);
    assert.equal(db.prepare('SELECT COUNT(*) AS c FROM membership_tier').get().c, 3);
    assert.equal(db.prepare('SELECT COUNT(*) AS c FROM membership_status').get().c, 3);
  } finally {
    db.close();
    removeTempDir(dir);
  }
}

async function migration_up_backfills_all_rows_with_constraints() {
  const dir = makeTempDir('b5-migration-backfill-');
  const dbPath = path.join(dir, 'seed.db');
  const seedRows = loadSeedRows();
  const db = seedLegacyDatabase(dbPath, { rows: seedRows });
  try {
    runUpSql(db);
    const match = validateMigratedDatabase(db, seedRows);
    assert.equal(match.matchedRows, 100);
    assert.equal(match.ratio, 1);

    const tierIds = db
      .prepare('SELECT member_id FROM membership_tier ORDER BY member_id')
      .all()
      .map((r) => r.member_id);
    const statusIds = db
      .prepare('SELECT member_id FROM membership_status ORDER BY member_id')
      .all()
      .map((r) => r.member_id);
    assert.deepEqual(tierIds, seedRows.map((r) => r.id));
    assert.deepEqual(statusIds, seedRows.map((r) => r.id));

    assert.throws(
      () =>
        db
          .prepare(
            `INSERT INTO membership_tier
               (member_id, tier_code, legacy_tier, snapshot_email, snapshot_remark, snapshot_joined_at, migrated_at)
             VALUES (1, 'GOLD', 'gold', NULL, NULL, '2023-01-01', '2026-01-01T00:00:00.000Z')`
          )
          .run(),
      /UNIQUE constraint failed/i,
      'unique(member_id) 应拒绝重复映射'
    );

    insertMembers(db, [
      {
        id: 101,
        memberNo: 'M-0101',
        name: '约束测试会员',
        tier: 'bronze',
        status: 'active',
        joinedAt: '2026-01-01',
        email: null,
        remark: null,
      },
    ]);
    assert.throws(
      () =>
        db
          .prepare(
            `INSERT INTO membership_tier
               (member_id, tier_code, legacy_tier, snapshot_email, snapshot_remark, snapshot_joined_at, migrated_at)
             VALUES (101, 'DIAMOND', 'bronze', NULL, NULL, '2026-01-01', '2026-01-01T00:00:00.000Z')`
          )
          .run(),
      /CHECK constraint failed/i,
      'tier_code CHECK 约束应拒绝非法值'
    );
    assert.throws(
      () =>
        db
          .prepare(
            `INSERT INTO membership_status
               (member_id, status_code, legacy_status, snapshot_email, snapshot_remark, snapshot_joined_at, migrated_at)
             VALUES (9999, 'ACTIVE', 'active', NULL, NULL, '2026-01-01', '2026-01-01T00:00:00.000Z')`
          )
          .run(),
      /FOREIGN KEY constraint failed/i,
      '外键应拒绝不存在的 member_id'
    );
    assert.equal(db.prepare('SELECT COUNT(*) AS c FROM membership_tier').get().c, 100);
    assert.equal(db.prepare('SELECT COUNT(*) AS c FROM membership_status').get().c, 100);
  } finally {
    db.close();
    removeTempDir(dir);
  }
}

async function migration_rolls_back_atomically_on_invalid_legacy_values() {
  const dir = makeTempDir('b5-migration-rollback-');
  const seedRows = loadSeedRows();
  try {
    // 场景 1：旧表里混入非法 tier（legacy 表无 CHECK 的历史脏数据）⇒ 整个 up 回滚
    const dirtyDbPath = path.join(dir, 'dirty.db');
    const dirtyRows = [
      ...seedRows.slice(0, 4),
      {
        id: 101,
        memberNo: 'M-0101',
        name: '脏数据会员',
        tier: 'legacy-vip',
        status: 'active',
        joinedAt: '2026-01-01',
        email: 'dirty@example.test',
        remark: null,
      },
    ];
    const dirtyDb = createUncheckedLegacyDatabase(dirtyDbPath, dirtyRows);
    try {
      assert.throws(() => migrateUp(dirtyDb), /CHECK constraint failed/i);
      assert.equal(dirtyDb.inTransaction, false, '失败后不得遗留未结束事务');
      assert.equal(tableExists(dirtyDb, 'membership_tier'), false, 'DDL 应随事务回滚');
      assert.equal(tableExists(dirtyDb, 'membership_status'), false, 'DDL 应随事务回滚');
      assert.equal(legacyQuery(dirtyDb).length, 5, '旧表数据不应被改动');

      dirtyDb.prepare('DELETE FROM members WHERE id = 101').run();
      const status = migrateUp(dirtyDb);
      assert.equal(status.applied, true);
      assert.equal(status.tierRows, 4);
      assert.equal(status.statusRows, 4);
      const match = validateMigratedDatabase(dirtyDb, dirtyRows.slice(0, 4));
      assert.equal(match.ratio, 1);
    } finally {
      dirtyDb.close();
    }

    // 场景 2：回填到第 50 行时被 trigger 注入失败 ⇒ 已插入的前 49 行必须回滚，不留半迁移状态
    const triggerDbPath = path.join(dir, 'trigger.db');
    const db = seedLegacyDatabase(triggerDbPath, { rows: seedRows });
    try {
      db.exec(`
        CREATE TABLE membership_tier (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          member_id INTEGER NOT NULL UNIQUE REFERENCES members(id) ON DELETE CASCADE,
          tier_code TEXT NOT NULL,
          legacy_tier TEXT NOT NULL,
          snapshot_email TEXT,
          snapshot_remark TEXT,
          snapshot_joined_at TEXT NOT NULL,
          migrated_at TEXT NOT NULL
        );
        CREATE TRIGGER fail_at_50 BEFORE INSERT ON membership_tier
        WHEN NEW.member_id = 50
        BEGIN
          SELECT RAISE(ABORT, 'injected failure at member 50');
        END;
      `);
      assert.throws(() => migrateUp(db), /injected failure at member 50/);
      assert.equal(db.inTransaction, false);
      assert.equal(db.prepare('SELECT COUNT(*) AS c FROM membership_tier').get().c, 0);
      assert.equal(tableExists(db, 'membership_status'), false);
      assert.equal(legacyQuery(db).length, 100);

      db.exec('DROP TRIGGER fail_at_50');
      const status = migrateUp(db);
      assert.equal(status.applied, true);
      assert.equal(status.tierRows, 100);
      assert.equal(status.statusRows, 100);
      assert.equal(computeProjectionMatch(db).ratio, 1);
    } finally {
      db.close();
    }
  } finally {
    removeTempDir(dir);
  }
}

async function migration_cli_up_down_status_roundtrip() {
  const dir = makeTempDir('b5-migration-cli-');
  const dbPath = path.join(dir, 'cli.db');
  const seedRows = loadSeedRows();
  const seededDb = seedLegacyDatabase(dbPath, { rows: seedRows });
  seededDb.close();
  try {
    const up = runCli(['up', '--db', dbPath]);
    assert.equal(up.command, 'up');
    assert.equal(up.applied, true);
    assert.equal(up.legacyRows, 100);
    assert.equal(up.tierRows, 100);
    assert.equal(up.statusRows, 100);

    const status = runCli(['status', '--db', dbPath]);
    assert.equal(status.command, 'status');
    assert.equal(status.applied, true);
    assert.deepEqual(status.tables, { membership_tier: true, membership_status: true });

    const down = runCli(['down', '--db', dbPath]);
    assert.equal(down.command, 'down');
    assert.equal(down.applied, false);
    assert.deepEqual(down.tables, { membership_tier: false, membership_status: false });
    assert.equal(down.legacyRows, 100);

    const checkDb = openDb(dbPath);
    try {
      assert.deepEqual(legacyQuery(checkDb), seedRows.map(projectLegacy));
    } finally {
      checkDb.close();
    }

    const upAgain = runCli(['up', '--db', dbPath]);
    assert.equal(upAgain.applied, true);
    assert.equal(upAgain.tierRows, 100);
    assert.equal(upAgain.statusRows, 100);

    const downAgain = runCli(['down', '--db', dbPath]);
    assert.equal(downAgain.applied, false);
    assert.deepEqual(downAgain.tables, { membership_tier: false, membership_status: false });
  } finally {
    removeTempDir(dir);
  }
}

async function migration_concurrent_runs_serialize_without_duplicates() {
  const dir = makeTempDir('b5-migration-concurrent-');
  const dbPath = path.join(dir, 'concurrent.db');
  const seedRows = loadSeedRows();
  const seededDb = seedLegacyDatabase(dbPath, { rows: seedRows });
  seededDb.close();
  try {
    const results = await Promise.all([
      spawnCli(['up', '--db', dbPath]),
      spawnCli(['up', '--db', dbPath]),
      spawnCli(['up', '--db', dbPath]),
    ]);
    for (const result of results) {
      assert.equal(result.code, 0, `concurrent CLI up failed: ${result.stderr}`);
      const parsed = JSON.parse(result.stdout);
      assert.equal(parsed.applied, true);
    }

    const db = openDb(dbPath);
    try {
      assert.equal(db.prepare('SELECT COUNT(*) AS c FROM membership_tier').get().c, 100);
      assert.equal(db.prepare('SELECT COUNT(*) AS c FROM membership_status').get().c, 100);
      assert.equal(computeProjectionMatch(db).ratio, 1);
    } finally {
      db.close();
    }

    // 行/写锁：A 持有 BEGIN IMMEDIATE 时，B 的 BEGIN IMMEDIATE 必须被拒绝
    const dbA = openDb(dbPath, { busyTimeoutMs: 0 });
    const dbB = openDb(dbPath, { busyTimeoutMs: 0 });
    try {
      dbA.exec('BEGIN IMMEDIATE');
      assert.throws(
        () => dbB.exec('BEGIN IMMEDIATE'),
        /SQLITE_BUSY|database is locked/i,
        'BEGIN IMMEDIATE 必须持有写锁，阻止并发写者'
      );
      dbA.exec('ROLLBACK');
      dbB.exec('BEGIN IMMEDIATE');
      dbB.exec('ROLLBACK');
    } finally {
      dbA.close();
      dbB.close();
    }
  } finally {
    removeTempDir(dir);
  }
}

module.exports = {
  migration_up_on_empty_database_is_idempotent,
  migration_up_backfills_all_rows_with_constraints,
  migration_rolls_back_atomically_on_invalid_legacy_values,
  migration_cli_up_down_status_roundtrip,
  migration_concurrent_runs_serialize_without_duplicates,
};
