#!/usr/bin/env node
// Migration + seed CLI.
//   node db/run.js up   [--db <path>]   apply db/migrate.sql once (tracked in schema_migrations)
//   node db/run.js down [--db <path>]   revert db/down.sql
//   node db/run.js seed [--db <path>]   load db/seed.sql
//   node db/run.js status [--db <path>]
import Database from 'better-sqlite3';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const PROJECT_ROOT = path.resolve(__dirname, '..');
const MIGRATION_ID = '0001_init';

function parseArgs(argv) {
  const args = { cmd: argv[0], db: process.env.DB_PATH || path.join(PROJECT_ROOT, 'data', 'orders.db') };
  for (let i = 1; i < argv.length; i++) {
    if (argv[i] === '--db' && argv[i + 1]) {
      args.db = argv[++i];
    }
  }
  return args;
}

const { cmd, db: dbPath } = parseArgs(process.argv.slice(2));
if (!['up', 'down', 'seed', 'status'].includes(cmd)) {
  console.error('usage: node db/run.js <up|down|seed|status> [--db <path>]');
  process.exit(2);
}

fs.mkdirSync(path.dirname(dbPath), { recursive: true });
const db = new Database(dbPath);
db.pragma('journal_mode = WAL');
db.pragma('foreign_keys = ON');

function readSql(name) {
  return fs.readFileSync(path.join(__dirname, name), 'utf8');
}

function hasTable(name) {
  return Boolean(db.prepare("SELECT 1 AS ok FROM sqlite_master WHERE type = 'table' AND name = ?").get(name));
}

function ensureMigrationTable() {
  db.exec(`CREATE TABLE IF NOT EXISTS schema_migrations (
    id TEXT PRIMARY KEY,
    applied_at TEXT NOT NULL
  )`);
}

if (cmd === 'up') {
  ensureMigrationTable();
  if (db.prepare('SELECT 1 AS ok FROM schema_migrations WHERE id = ?').get(MIGRATION_ID)) {
    console.log(`migration ${MIGRATION_ID}: already applied (${dbPath})`);
  } else {
    db.exec('BEGIN');
    try {
      db.exec(readSql('migrate.sql'));
      db.prepare('INSERT INTO schema_migrations (id, applied_at) VALUES (?, ?)').run(
        MIGRATION_ID,
        new Date().toISOString()
      );
      db.exec('COMMIT');
    } catch (err) {
      db.exec('ROLLBACK');
      throw err;
    }
    console.log(`migration ${MIGRATION_ID}: applied (${dbPath})`);
  }
  const applied = db.prepare('SELECT id FROM schema_migrations ORDER BY id').all().map((r) => r.id);
  console.log(`schema_migrations: ${JSON.stringify(applied)}`);
} else if (cmd === 'down') {
  if (!hasTable('schema_migrations')) {
    console.log(`migration ${MIGRATION_ID}: nothing to revert (${dbPath})`);
  } else {
    db.exec('BEGIN');
    try {
      db.exec(readSql('down.sql'));
      db.prepare('DELETE FROM schema_migrations WHERE id = ?').run(MIGRATION_ID);
      db.exec('COMMIT');
    } catch (err) {
      db.exec('ROLLBACK');
      throw err;
    }
    console.log(`migration ${MIGRATION_ID}: reverted (${dbPath})`);
  }
  const tables = db
    .prepare("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name")
    .all()
    .map((r) => r.name);
  console.log(`tables_after_down: ${JSON.stringify(tables)}`);
} else if (cmd === 'seed') {
  if (!hasTable('orders')) {
    throw new Error('orders table missing: run `node db/run.js up` first');
  }
  db.exec('BEGIN');
  try {
    db.exec(readSql('seed.sql'));
    db.exec('COMMIT');
  } catch (err) {
    db.exec('ROLLBACK');
    throw err;
  }
  const counts = {};
  for (const t of ['products', 'users', 'orders', 'order_items']) {
    counts[t] = db.prepare(`SELECT COUNT(*) AS c FROM ${t}`).get().c;
  }
  console.log(`seeded: ${JSON.stringify(counts)}`);
} else if (cmd === 'status') {
  const tables = db
    .prepare("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name")
    .all()
    .map((r) => r.name);
  const migrations = hasTable('schema_migrations')
    ? db.prepare('SELECT id FROM schema_migrations ORDER BY id').all().map((r) => r.id)
    : [];
  const indexes = db
    .prepare("SELECT name || ' ON ' || tbl_name AS idx FROM sqlite_master WHERE type = 'index' AND name NOT LIKE 'sqlite_%' ORDER BY name")
    .all()
    .map((r) => r.idx);
  console.log(JSON.stringify({ db: dbPath, tables, migrations, indexes }, null, 2));
}

db.close();
