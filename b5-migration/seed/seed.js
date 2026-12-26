#!/usr/bin/env node
'use strict';

/**
 * 把虚构的会籍种子数据写入新的 SQLite 数据库文件。
 * 数据来源：seed/members.seed.json（由本文件生成时固定、可重现）；
 * 结构来源：seed/legacy_schema.sql。
 *
 * 用法：node seed/seed.js [--db data/legacy.db]
 */

const fs = require('node:fs');
const path = require('node:path');
const Database = require('better-sqlite3');

const SEED_DIR = __dirname;
const SCHEMA_PATH = path.join(SEED_DIR, 'legacy_schema.sql');
const SEED_JSON_PATH = path.join(SEED_DIR, 'members.seed.json');

function loadSeedRows() {
  return JSON.parse(fs.readFileSync(SEED_JSON_PATH, 'utf8'));
}

function parseDbArg(argv) {
  const idx = argv.indexOf('--db');
  if (idx !== -1 && argv[idx + 1]) return argv[idx + 1];
  return path.join(__dirname, '..', 'data', 'legacy.db');
}

function seedDatabase(dbPath, { rows = loadSeedRows(), schemaPath = SCHEMA_PATH } = {}) {
  fs.mkdirSync(path.dirname(dbPath), { recursive: true });
  for (const suffix of ['', '-wal', '-shm']) {
    fs.rmSync(dbPath + suffix, { force: true });
  }

  const db = new Database(dbPath);
  try {
    db.pragma('journal_mode = DELETE');
    db.exec(fs.readFileSync(schemaPath, 'utf8'));

    const insertMember = db.prepare(`
      INSERT INTO members (id, member_no, name, tier, status, joined_at, email, remark)
      VALUES (@id, @member_no, @name, @tier, @status, @joined_at, @email, @remark)
    `);
    const insertAll = db.transaction((items) => {
      for (const item of items) {
        insertMember.run({
          id: item.id,
          member_no: item.memberNo,
          name: item.name,
          tier: item.tier,
          status: item.status,
          joined_at: item.joinedAt,
          email: item.email,
          remark: item.remark,
        });
      }
    });
    insertAll(rows);
    return { dbPath, rowCount: rows.length };
  } finally {
    db.close();
  }
}

function main() {
  const dbPath = parseDbArg(process.argv.slice(2));
  const result = seedDatabase(dbPath);
  console.log(`seed ok: ${result.rowCount} legacy members -> ${dbPath}`);
}

if (require.main === module) {
  main();
}

module.exports = { seedDatabase, loadSeedRows, parseDbArg, SCHEMA_PATH, SEED_JSON_PATH };
