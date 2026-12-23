import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import pg from 'pg';

const { Client } = pg;
const here = path.dirname(fileURLToPath(import.meta.url));
const databaseUrl =
  process.env.DATABASE_URL ||
  'postgres://postgres:postgres@127.0.0.1:5433/membership';

const files = ['schema.sql', 'migrate-up.sql', 'fix-trigger.sql'];
const client = new Client({ connectionString: databaseUrl });
await client.connect();
try {
  for (const file of files) {
    const sql = readFileSync(path.join(here, file), 'utf8');
    await client.query(sql);
  }
  const legacy = await client.query(
    'SELECT count(*)::int AS n FROM legacy_membership'
  );
  const migrated = await client.query(
    'SELECT count(*)::int AS n FROM membership'
  );
  console.log(
    `seeded legacy_membership=${legacy.rows[0].n}, membership=${migrated.rows[0].n}`
  );
} finally {
  await client.end();
}
