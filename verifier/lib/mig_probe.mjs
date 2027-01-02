import path from 'node:path';
import { pathToFileURL } from 'node:url';

function parseArgs(argv) {
  const args = { adapter: null, db: null, command: null, tables: [] };
  for (let i = 0; i < argv.length; i += 1) {
    const token = argv[i];
    if (token === '--adapter') args.adapter = argv[++i];
    else if (token === '--db') args.db = argv[++i];
    else if (token === '--command') args.command = argv[++i];
    else if (token === '--tables') args.tables = argv[++i].split(',').filter(Boolean);
    else throw new Error(`unknown argument: ${token}`);
  }
  if (!args.adapter || !args.db || !args.command) {
    throw new Error('usage: mig_probe.mjs --adapter <path> --db <path> --command <ready|clean|tables> [--tables a,b,c]');
  }
  return args;
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const adapterUrl = pathToFileURL(path.resolve(args.adapter)).href;
  const { openDatabase } = await import(adapterUrl);
  const db = await openDatabase(args.db, { writable: false });

  try {
    const tableRows = db.all(
      "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    );
    const tables = tableRows.map((r) => r.name);
    let versions = [];
    if (tables.includes('schema_migrations')) {
      versions = db
        .all('SELECT version FROM schema_migrations ORDER BY version')
        .map((r) => r.version);
    }
    const detail = `tables=[${tables.join(',')}] schema_migrations=[${versions.join(',')}] driver=${db.driver}`;

    if (args.command === 'tables') {
      console.log(JSON.stringify({ tables, versions, driver: db.driver }));
      return;
    }

    const expected = args.tables;
    if (expected.length === 0) throw new Error('--tables is required for assertion commands');

    if (args.command === 'ready') {
      const missing = expected.filter((name) => !tables.includes(name));
      if (missing.length > 0) {
        throw new Error(`missing tables: ${missing.join(',')} (${detail})`);
      }
      if (versions.length === 0) {
        throw new Error(`schema_migrations has no applied version (${detail})`);
      }
      console.log(detail);
      return;
    }

    if (args.command === 'clean') {
      const leftovers = expected.filter((name) => tables.includes(name));
      if (leftovers.length > 0) {
        throw new Error(`tables still present after down: ${leftovers.join(',')} (${detail})`);
      }
      if (versions.length > 0) {
        throw new Error(`schema_migrations still has versions after down: ${versions.join(',')}`);
      }
      console.log(detail);
      return;
    }

    throw new Error(`unknown command: ${args.command}`);
  } finally {
    db.close();
  }
}

main().catch((err) => {
  console.error(err?.message || String(err));
  process.exit(1);
});