#!/usr/bin/env node
'use strict';

const fs = require('node:fs');
const path = require('node:path');
const Database = require('better-sqlite3');

const MIGRATIONS_DIR = __dirname;
const DEFAULT_DB_PATH = path.join(__dirname, '..', '..', 'data', 'solution.db');

function resolveDbPath(dbPath) {
  return dbPath || process.env.B5_DB_PATH || DEFAULT_DB_PATH;
}

function openDb(dbPath) {
  const db = new Database(resolveDbPath(dbPath));
  db.pragma('busy_timeout = 5000');
  db.pragma('foreign_keys = ON');
  return db;
}

/**
 * 执行一个迁移 SQL 文件。SQL 文件自带 BEGIN IMMEDIATE / COMMIT；
 * 失败时若事务仍然打开则显式 ROLLBACK，保证不留部分迁移结果。
 */
function execMigrationFile(db, filePath) {
  const sql = fs.readFileSync(filePath, 'utf8');
  if (!/^\s*BEGIN\s+IMMEDIATE\s*;/im.test(sql)) {
    throw new Error(`migration file must start a BEGIN IMMEDIATE transaction: ${filePath}`);
  }
  try {
    db.exec(sql);
  } catch (err) {
    if (db.inTransaction) db.exec('ROLLBACK');
    throw err;
  }
}

function tableExists(db, name) {
  return Boolean(
    db.prepare("SELECT 1 AS ok FROM sqlite_master WHERE type = 'table' AND name = ?").get(name)
  );
}

function countRows(db, table) {
  return db.prepare(`SELECT COUNT(*) AS count FROM ${table}`).get().count;
}

function migrationStatus(db) {
  const tables = {
    membership_tier: tableExists(db, 'membership_tier'),
    membership_status: tableExists(db, 'membership_status'),
  };
  const legacyRows = tableExists(db, 'members') ? countRows(db, 'members') : 0;
  const tierRows = tables.membership_tier ? countRows(db, 'membership_tier') : 0;
  const statusRows = tables.membership_status ? countRows(db, 'membership_status') : 0;
  const applied =
    tables.membership_tier && tables.membership_status && tierRows === legacyRows && statusRows === legacyRows;
  return {
    applied,
    tables,
    legacyRows,
    tierRows,
    statusRows,
    missingTierRows: Math.max(legacyRows - tierRows, 0),
    missingStatusRows: Math.max(legacyRows - statusRows, 0),
  };
}

function migrateUp(db, migrationsDir = MIGRATIONS_DIR) {
  execMigrationFile(db, path.join(migrationsDir, 'up.sql'));
  return migrationStatus(db);
}

function migrateDown(db, migrationsDir = MIGRATIONS_DIR) {
  execMigrationFile(db, path.join(migrationsDir, 'down.sql'));
  return migrationStatus(db);
}

function parseArgs(argv) {
  const args = { command: argv[0] || 'status', dbPath: null };
  const idx = argv.indexOf('--db');
  if (idx !== -1 && argv[idx + 1]) args.dbPath = argv[idx + 1];
  if (!['up', 'down', 'status'].includes(args.command)) {
    throw new Error(`unknown command "${args.command}" (expected up | down | status)`);
  }
  return args;
}

function main() {
  const { command, dbPath } = parseArgs(process.argv.slice(2));
  const resolved = resolveDbPath(dbPath);
  if (!fs.existsSync(resolved)) {
    throw new Error(`database not found at ${resolved}; seed it first`);
  }
  const db = openDb(resolved);
  try {
    const result =
      command === 'up' ? migrateUp(db) : command === 'down' ? migrateDown(db) : migrationStatus(db);
    console.log(
      JSON.stringify({ command, db: resolved, ...result }, null, 2)
    );
  } finally {
    db.close();
  }
}

if (require.main === module) {
  try {
    main();
  } catch (err) {
    console.error(`migration failed: ${err.message}`);
    process.exit(1);
  }
}

module.exports = {
  MIGRATIONS_DIR,
  resolveDbPath,
  openDb,
  execMigrationFile,
  migrationStatus,
  migrateUp,
  migrateDown,
};
