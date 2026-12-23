import fs from 'node:fs';
import path from 'node:path';
import Database from 'better-sqlite3';

export const ALLOWED_ROLES = ['silver', 'gold', 'family', 'student', 'corporate'];

export const SEED_MEMBERS = [
  {
    id: 'm-1001',
    name: '林小满（虚构）',
    email: 'lin.xiaoman@example.test',
    status: 'active',
    legacy_role: 'silver',
    legacy_changed_at: '2026-01-05T09:00:00.000Z',
  },
  {
    id: 'm-1002',
    name: '周远（虚构）',
    email: 'zhou.yuan@example.test',
    status: 'active',
    legacy_role: 'gold',
    legacy_changed_at: '2026-01-06T09:00:00.000Z',
  },
];

export function createDb(dbPath) {
  if (dbPath && dbPath !== ':memory:') {
    fs.mkdirSync(path.dirname(dbPath), { recursive: true });
  }
  const db = new Database(dbPath || ':memory:');
  db.pragma('journal_mode = WAL');
  db.pragma('foreign_keys = ON');
  initSchema(db);
  seedIfEmpty(db);
  return db;
}

export function initSchema(db) {
  db.exec(`
    CREATE TABLE IF NOT EXISTS members (
      id TEXT PRIMARY KEY,
      name TEXT NOT NULL,
      email TEXT NOT NULL,
      status TEXT NOT NULL DEFAULT 'active',
      legacy_role TEXT NOT NULL,
      created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS member_roles (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      member_id TEXT NOT NULL REFERENCES members(id),
      role TEXT NOT NULL,
      added_at TEXT NOT NULL,
      submission_id TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_member_roles_member ON member_roles(member_id);
    CREATE TABLE IF NOT EXISTS member_history (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      member_id TEXT NOT NULL REFERENCES members(id),
      field TEXT NOT NULL,
      old_value TEXT,
      new_value TEXT NOT NULL,
      changed_at TEXT NOT NULL,
      source TEXT NOT NULL DEFAULT 'seed_legacy',
      request_fingerprint TEXT
    );
    CREATE INDEX IF NOT EXISTS idx_member_history_member ON member_history(member_id);
  `);
}

export function seedIfEmpty(db) {
  const count = db.prepare('SELECT COUNT(*) AS n FROM members').get().n;
  if (count > 0) return false;
  const insertMember = db.prepare(
    `INSERT INTO members (id, name, email, status, legacy_role, created_at)
     VALUES (@id, @name, @email, @status, @legacy_role, @created_at)`
  );
  const insertHistory = db.prepare(
    `INSERT INTO member_history (member_id, field, old_value, new_value, changed_at, source, request_fingerprint)
     VALUES (?, 'member_role', NULL, ?, ?, 'seed_legacy', NULL)`
  );
  const tx = db.transaction(() => {
    for (const m of SEED_MEMBERS) {
      insertMember.run({ ...m, created_at: m.legacy_changed_at });
      insertHistory.run(m.id, m.legacy_role, m.legacy_changed_at);
    }
  });
  tx();
  return true;
}
