import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { openDatabase } from '../src/lib/db/adapter.mjs';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const MIGRATIONS_DIR = path.resolve(__dirname, '..', 'migrations');

function parseArgs(argv) {
  const args = { command: 'up', db: process.env.DATABASE_PATH || './data/app.db' };
  const positional = [];
  for (let i = 0; i < argv.length; i += 1) {
    const token = argv[i];
    if (token === '--db') {
      args.db = argv[++i];
    } else if (token.startsWith('--db=')) {
      args.db = token.slice('--db='.length);
    } else if (token.startsWith('--')) {
      throw new Error(`unknown option: ${token}`);
    } else {
      positional.push(token);
    }
  }
  if (positional[0]) args.command = positional[0];
  if (!['up', 'down', 'status'].includes(args.command)) {
    throw new Error(`unknown command: ${args.command} (expected up|down|status)`);
  }
  return args;
}

function loadMigrations() {
  const entries = fs.readdirSync(MIGRATIONS_DIR);
  const byVersion = new Map();
  for (const file of entries) {
    const match = /^(\d+_[^.]+)\.(up|down)\.sql$/.exec(file);
    if (!match) continue;
    const [, version, direction] = match;
    if (!byVersion.has(version)) byVersion.set(version, {});
    byVersion.get(version)[direction] = fs.readFileSync(path.join(MIGRATIONS_DIR, file), 'utf8');
  }
  return [...byVersion.entries()]
    .map(([version, parts]) => ({
      version,
      up: parts.up ?? '',
      down: parts.down ?? ''
    }))
    .sort((a, b) => a.version.localeCompare(b.version));
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const dbPath = path.resolve(args.db);
  const db = await openDatabase(dbPath, { writable: true });

  db.exec(`
    CREATE TABLE IF NOT EXISTS schema_migrations (
      version TEXT PRIMARY KEY,
      applied_at TEXT NOT NULL
    );
  `);

  const migrations = loadMigrations();
  const applied = () =>
    new Set(db.all('SELECT version FROM schema_migrations ORDER BY version').map((r) => r.version));

  if (args.command === 'status') {
    const done = applied();
    for (const m of migrations) {
      console.log(`${done.has(m.version) ? 'applied' : 'pending'} ${m.version}`);
    }
    db.close();
    return;
  }

  if (args.command === 'up') {
    const done = applied();
    const pending = migrations.filter((m) => !done.has(m.version));
    if (pending.length === 0) {
      console.log('migrate up: nothing to apply');
    }
    for (const migration of pending) {
      db.exec('BEGIN');
      try {
        if (migration.up.trim()) db.exec(migration.up);
        db.run('INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)', [
          migration.version,
          new Date().toISOString()
        ]);
        db.exec('COMMIT');
      } catch (err) {
        db.exec('ROLLBACK');
        throw err;
      }
      console.log(`migrate up: applied ${migration.version}`);
    }
  } else if (args.command === 'down') {
    const done = applied();
    const reverting = migrations.filter((m) => done.has(m.version)).reverse();
    if (reverting.length === 0) {
      console.log('migrate down: nothing to revert');
    }
    for (const migration of reverting) {
      db.exec('BEGIN');
      try {
        if (migration.down.trim()) db.exec(migration.down);
        db.run('DELETE FROM schema_migrations WHERE version = ?', [migration.version]);
        db.exec('COMMIT');
      } catch (err) {
        db.exec('ROLLBACK');
        throw err;
      }
      console.log(`migrate down: reverted ${migration.version}`);
    }
  }

  db.persist();
  db.close();
  const relativeDb = path.relative(process.cwd(), dbPath);
  const displayDb = relativeDb && !relativeDb.startsWith('..') ? relativeDb : path.basename(dbPath);
  console.log(`migrate ${args.command}: done (driver=${db.driver}, db=${displayDb})`);
}

main().catch((err) => {
  console.error(err?.stack || String(err));
  process.exit(1);
});