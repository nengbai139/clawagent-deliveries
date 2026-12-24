import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createDb, SEED_MEMBERS } from './db.js';

const here = path.dirname(fileURLToPath(import.meta.url));
const defaultPath = path.resolve(here, '..', 'data', 'members.db');
const dbPath = process.env.DB_PATH || defaultPath;
const db = createDb(dbPath);
const count = db.prepare('SELECT COUNT(*) AS n FROM members').get().n;
console.log(JSON.stringify({ dbPath, members: count, seedIds: SEED_MEMBERS.map((m) => m.id) }));
db.close();
