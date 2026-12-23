import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import pg from 'pg';

const { Client } = pg;
const here = path.dirname(fileURLToPath(import.meta.url));
const databaseUrl =
  process.env.DATABASE_URL ||
  'postgres://postgres:postgres@127.0.0.1:5433/membership';

const sql = readFileSync(path.join(here, 'schema.sql'), 'utf8');
const client = new Client({ connectionString: databaseUrl });
await client.connect();
try {
  await client.query(sql);
  const { rows } = await client.query(
    'SELECT count(*)::int AS n FROM legacy_membership'
  );
  console.log(`seeded legacy_membership: ${rows[0].n} rows`);
} finally {
  await client.end();
}
