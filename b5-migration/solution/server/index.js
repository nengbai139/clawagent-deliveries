#!/usr/bin/env node
'use strict';

const { openSolutionDb, resolveDbPath } = require('./db');
const { createSolutionApp } = require('./app');
const { migrateUp, migrationStatus } = require('../migrations/run');

const port = Number.parseInt(process.env.PORT || '4102', 10);
const dbPath = resolveDbPath();
const db = openSolutionDb(dbPath);

// 启动时默认自动执行迁移（可用 B5_AUTO_MIGRATE=0 关闭）。
if (process.env.B5_AUTO_MIGRATE !== '0') {
  const before = migrationStatus(db);
  if (!before.applied) {
    const after = migrateUp(db);
    console.log(`auto-migrated: legacy=${after.legacyRows} tier=${after.tierRows} status=${after.statusRows}`);
  }
}

const app = createSolutionApp({ db });
const server = app.listen(port, () => {
  console.log(`migrated solution server listening on http://127.0.0.1:${port} (db=${dbPath})`);
});

function shutdown() {
  server.close(() => {
    db.close();
    process.exit(0);
  });
}

process.on('SIGINT', shutdown);
process.on('SIGTERM', shutdown);

module.exports = { server };
