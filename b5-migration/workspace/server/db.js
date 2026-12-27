'use strict';

const fs = require('node:fs');
const path = require('node:path');
const Database = require('better-sqlite3');

const DEFAULT_DB_PATH = path.join(__dirname, '..', '..', 'data', 'legacy.db');

function resolveDbPath(dbPath) {
  return dbPath || process.env.B5_DB_PATH || DEFAULT_DB_PATH;
}

function openLegacyDb(dbPath) {
  const resolved = resolveDbPath(dbPath);
  if (!fs.existsSync(resolved)) {
    throw new Error(
      `legacy database not found at ${resolved}; run "npm run seed" from b5-migration/ first`
    );
  }
  const db = new Database(resolved);
  db.pragma('foreign_keys = ON');
  return db;
}

module.exports = { openLegacyDb, resolveDbPath, DEFAULT_DB_PATH };
