#!/usr/bin/env node
'use strict';

const { openLegacyDb, resolveDbPath } = require('./db');
const { createLegacyApp } = require('./app');

const port = Number.parseInt(process.env.PORT || '4101', 10);
const dbPath = resolveDbPath();
const db = openLegacyDb(dbPath);
const app = createLegacyApp({ db });

const server = app.listen(port, () => {
  console.log(`legacy workspace server listening on http://127.0.0.1:${port} (db=${dbPath})`);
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
