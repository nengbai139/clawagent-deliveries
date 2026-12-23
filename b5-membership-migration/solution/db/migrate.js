import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import pg from 'pg';

const { Client } = pg;
const here = path.dirname(fileURLToPath(import.meta.url));
const databaseUrl =
  process.env.DATABASE_URL ||
  'postgres://postgres:postgres@127.0.0.1:5433/membership';

const direction = process.argv[2];
const filesByDirection = {
  up: ['migrate-up.sql', 'fix-trigger.sql'],
  down: ['migrate-down.sql'],
};
const files = filesByDirection[direction];
if (!files) {
  console.error('usage: node db/migrate.js <up|down>');
  process.exit(2);
}

const client = new Client({ connectionString: databaseUrl });
await client.connect();
try {
  for (const file of files) {
    const sql = readFileSync(path.join(here, file), 'utf8');
    await client.query(sql);
  }
  console.log(`migration ${direction} applied: ${files.join(', ')}`);
} finally {
  await client.end();
}
