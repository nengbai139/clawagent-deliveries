'use strict';

const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const assert = require('node:assert/strict');
const Database = require('better-sqlite3');

const B5_ROOT = path.join(__dirname, '..', '..');
const SEED_JSON_PATH = path.join(B5_ROOT, 'seed', 'members.seed.json');
const LEGACY_SCHEMA_PATH = path.join(B5_ROOT, 'seed', 'legacy_schema.sql');
const MIGRATIONS_DIR = path.join(B5_ROOT, 'solution', 'migrations');

function loadSeedRows() {
  return JSON.parse(fs.readFileSync(SEED_JSON_PATH, 'utf8'));
}

function readText(relPath) {
  return fs.readFileSync(path.join(B5_ROOT, relPath), 'utf8');
}

function makeTempDir(prefix = 'b5-verify-') {
  return fs.mkdtempSync(path.join(os.tmpdir(), prefix));
}

function removeTempDir(dir) {
  fs.rmSync(dir, { recursive: true, force: true });
}

function openDb(dbPath, { busyTimeoutMs = 5000, foreignKeys = true } = {}) {
  const db = new Database(dbPath);
  db.pragma(`busy_timeout = ${busyTimeoutMs}`);
  if (foreignKeys) db.pragma('foreign_keys = ON');
  return db;
}

function insertMembers(db, rows) {
  const stmt = db.prepare(
    `INSERT INTO members (id, member_no, name, tier, status, joined_at, email, remark)
     VALUES (@id, @member_no, @name, @tier, @status, @joined_at, @email, @remark)`
  );
  const tx = db.transaction((items) => {
    for (const row of items) {
      stmt.run({
        id: row.id,
        member_no: row.memberNo,
        name: row.name,
        tier: row.tier,
        status: row.status,
        joined_at: row.joinedAt,
        email: row.email,
        remark: row.remark,
      });
    }
  });
  tx(rows);
}

function seedLegacyDatabase(dbPath, { rows = loadSeedRows(), schema = true } = {}) {
  fs.mkdirSync(path.dirname(dbPath), { recursive: true });
  for (const suffix of ['', '-wal', '-shm']) fs.rmSync(dbPath + suffix, { force: true });
  const db = openDb(dbPath);
  if (schema) db.exec(fs.readFileSync(LEGACY_SCHEMA_PATH, 'utf8'));
  insertMembers(db, rows);
  return db;
}

/**
 * 测试“非法旧值触发迁移失败”时用：与 legacy_schema.sql 同样的列，
 * 但故意不带 CHECK，便于写入一条 tier='legacy-vip' 的脏数据。
 */
function createUncheckedLegacyDatabase(dbPath, rows) {
  fs.mkdirSync(path.dirname(dbPath), { recursive: true });
  for (const suffix of ['', '-wal', '-shm']) fs.rmSync(dbPath + suffix, { force: true });
  const db = openDb(dbPath);
  db.exec(`
    CREATE TABLE members (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      member_no TEXT NOT NULL UNIQUE,
      name TEXT NOT NULL,
      tier TEXT NOT NULL,
      status TEXT NOT NULL,
      joined_at TEXT NOT NULL,
      email TEXT,
      remark TEXT
    );
  `);
  insertMembers(db, rows);
  return db;
}

function legacyQuery(db) {
  return db
    .prepare(
      `SELECT id, member_no AS memberNo, name, tier, status,
              joined_at AS joinedAt, email, remark
       FROM members ORDER BY id`
    )
    .all();
}

function tableExists(db, name) {
  return Boolean(
    db.prepare("SELECT 1 AS ok FROM sqlite_master WHERE type = 'table' AND name = ?").get(name)
  );
}

function tableColumns(db, table) {
  return db.prepare(`PRAGMA table_info(${table})`).all().map((c) => c.name);
}

function uniqueIndexes(db, table) {
  const list = db.prepare(`PRAGMA index_list(${table})`).all();
  return list
    .filter((idx) => idx.unique === 1)
    .map((idx) => ({
      name: idx.name,
      columns: db.prepare(`PRAGMA index_info(${idx.name})`).all().map((c) => c.name),
    }));
}

function hasUniqueOn(db, table, column) {
  return uniqueIndexes(db, table).some((idx) => idx.columns.length === 1 && idx.columns[0] === column);
}

/**
 * verifier 自己的迁移 SQL 执行器：校验脚本带 BEGIN IMMEDIATE，
 * 出错时主动 ROLLBACK（不依赖 reference solution 的实现）。
 */
function runSqlFile(db, filePath) {
  const sql = fs.readFileSync(filePath, 'utf8');
  assert.match(
    sql,
    /^\s*BEGIN\s+IMMEDIATE\s*;/im,
    `${path.basename(filePath)} 必须以 BEGIN IMMEDIATE 开启事务（行/写锁）`
  );
  try {
    db.exec(sql);
  } catch (err) {
    if (db.inTransaction) db.exec('ROLLBACK');
    throw err;
  }
}

function runUpSql(db, migrationsDir = MIGRATIONS_DIR) {
  runSqlFile(db, path.join(migrationsDir, 'up.sql'));
}

function runDownSql(db, migrationsDir = MIGRATIONS_DIR) {
  runSqlFile(db, path.join(migrationsDir, 'down.sql'));
}

async function withServer(app, fn) {
  const server = app.listen(0, '127.0.0.1');
  await new Promise((resolve, reject) => {
    server.once('listening', resolve);
    server.once('error', reject);
  });
  const { port } = server.address();
  const baseUrl = `http://127.0.0.1:${port}`;
  try {
    return await fn(baseUrl);
  } finally {
    if (typeof server.closeAllConnections === 'function') server.closeAllConnections();
    await new Promise((resolve) => server.close(resolve));
  }
}

async function httpJson(url, options = {}) {
  const res = await fetch(url, options);
  const text = await res.text();
  let body = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch (err) {
    body = { parseError: err.message, raw: text };
  }
  return { status: res.status, headers: res.headers, body, text };
}

function postJson(url, payload, options = {}) {
  return httpJson(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    body: JSON.stringify(payload),
  });
}

function projectLegacy(row) {
  return {
    id: row.id,
    memberNo: row.memberNo,
    name: row.name,
    tier: row.tier,
    status: row.status,
    joinedAt: row.joinedAt,
    email: row.email,
    remark: row.remark,
  };
}

function currentMigratedProjection(db) {
  return db
    .prepare(
      `SELECT m.id,
              m.member_no AS memberNo,
              m.name,
              t.legacy_tier AS tier,
              s.legacy_status AS status,
              m.joined_at AS joinedAt,
              t.snapshot_email AS email,
              t.snapshot_remark AS remark
       FROM members m
       INNER JOIN membership_tier t ON t.member_id = m.id
       INNER JOIN membership_status s ON s.member_id = m.id
       ORDER BY m.id`
    )
    .all();
}

module.exports = {
  B5_ROOT,
  SEED_JSON_PATH,
  LEGACY_SCHEMA_PATH,
  MIGRATIONS_DIR,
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
  tableColumns,
  uniqueIndexes,
  hasUniqueOn,
  runSqlFile,
  runUpSql,
  runDownSql,
  withServer,
  httpJson,
  postJson,
  projectLegacy,
  currentMigratedProjection,
};
