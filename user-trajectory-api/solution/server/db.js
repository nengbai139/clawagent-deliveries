'use strict';

/**
 * SQLite 存储层（sql.js：纯 WASM，无原生编译依赖，Node >= 18 可用）。
 * 数据库文件路径由环境变量 DATABASE_PATH 指定，默认 server/data/trajectory.sqlite。
 */

const fs = require('node:fs');
const path = require('node:path');
const initSqlJs = require('sql.js');

const DEFAULT_DATABASE_PATH = path.join(__dirname, 'data', 'trajectory.sqlite');

const SCHEMA_SQL = `
  CREATE TABLE IF NOT EXISTS events (
    event_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    received_at TEXT NOT NULL
  );
  CREATE INDEX IF NOT EXISTS idx_events_user_order
    ON events (user_id, timestamp DESC, event_id ASC);
`;

function rowToEvent(row) {
  return {
    eventId: row.event_id,
    userId: row.user_id,
    eventType: row.event_type,
    timestamp: row.timestamp,
    receivedAt: row.received_at,
  };
}

async function openDatabase() {
  const wasmDir = path.dirname(require.resolve('sql.js'));
  const SQL = await initSqlJs({
    locateFile: (file) => path.join(wasmDir, file),
  });

  const databasePath = process.env.DATABASE_PATH || DEFAULT_DATABASE_PATH;
  fs.mkdirSync(path.dirname(databasePath), { recursive: true });

  const existing = fs.existsSync(databasePath) ? fs.readFileSync(databasePath) : null;
  const db = existing && existing.length > 0 ? new SQL.Database(existing) : new SQL.Database();
  db.exec(SCHEMA_SQL);

  const persist = () => {
    fs.writeFileSync(databasePath, Buffer.from(db.export()));
  };
  persist();

  const all = (sql, params = []) => {
    const stmt = db.prepare(sql);
    try {
      stmt.bind(params);
      const rows = [];
      while (stmt.step()) rows.push(stmt.getAsObject());
      return rows;
    } finally {
      stmt.free();
    }
  };

  const get = (sql, params = []) => all(sql, params)[0] || null;

  const run = (sql, params = []) => {
    db.run(sql, params);
    persist();
  };

  return {
    db,
    databasePath,
    all,
    get,
    run,
    persist,
    close: () => db.close(),
  };
}

module.exports = { openDatabase, rowToEvent, DEFAULT_DATABASE_PATH };