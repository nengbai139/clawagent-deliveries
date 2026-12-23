import Database from 'better-sqlite3';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createTracer } from './trace.js';

export const PROJECT_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

export function defaultDbPath() {
  return process.env.DB_PATH || path.join(PROJECT_ROOT, 'data', 'orders.db');
}

export function openDb(dbPath = defaultDbPath(), { trace = true } = {}) {
  fs.mkdirSync(path.dirname(dbPath), { recursive: true });
  const raw = new Database(dbPath);
  raw.pragma('journal_mode = WAL');
  raw.pragma('foreign_keys = ON');
  if (!trace) {
    return { db: raw, tracer: null };
  }
  const tracer = createTracer(raw);
  return { db: tracer.db, tracer };
}
