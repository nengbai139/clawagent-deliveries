#!/usr/bin/env node
import fs from 'node:fs';
import { createApp } from './app.js';
import { openDb, defaultDbPath, PROJECT_ROOT } from './db.js';
import { createTtlCache } from './cache.js';

function parseArgs(argv) {
  const args = {
    port: Number(process.env.PORT || 3000),
    dbPath: defaultDbPath()
  };
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === '--port' && argv[i + 1]) args.port = Number(argv[++i]);
    else if (argv[i] === '--db' && argv[i + 1]) args.dbPath = argv[++i];
  }
  return args;
}

const { port, dbPath } = parseArgs(process.argv.slice(2));
if (!Number.isInteger(port) || port < 1 || port > 65535) {
  console.error(`[server] invalid port: ${port}`);
  process.exit(2);
}
if (!fs.existsSync(dbPath)) {
  console.error(
    `[server] database not found at ${dbPath}. Run: node db/run.js up && node db/run.js seed (or set DB_PATH)`
  );
  process.exit(2);
}

const { db, tracer } = openDb(dbPath);
const cache = createTtlCache();
const app = createApp({ db, tracer, cache, projectRoot: PROJECT_ROOT });

const server = app.listen(port, '127.0.0.1', () => {
  const cacheStats = cache.stats();
  console.log(
    `[server] listening on http://127.0.0.1:${port} (db=${dbPath}, CACHE_TTL_MS=${cacheStats.ttlMs}, CACHE_MAX_ENTRIES=${cacheStats.maxEntries})`
  );
});

server.on('error', (err) => {
  if (err.code === 'EADDRINUSE') {
    console.error(
      `[server] port ${port} is already in use. Stop the process using it or choose another port via --port <N> / PORT.`
    );
  } else {
    console.error('[server] failed to start:', err.message);
  }
  process.exit(1);
});

function shutdown() {
  server.close(() => {
    try {
      db.close();
    } catch {
      // ignore
    }
    process.exit(0);
  });
  setTimeout(() => process.exit(0), 1000).unref();
}
process.on('SIGINT', shutdown);
process.on('SIGTERM', shutdown);
