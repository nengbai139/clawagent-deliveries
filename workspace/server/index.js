import path from 'node:path';
import { fileURLToPath } from 'node:url';
import express from 'express';
import { createDb } from './db.js';
import { registerMemberRoutes } from './routes/member.js';

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, '..');

export function createApp(db) {
  const app = express();
  app.use(express.json());
  app.get('/health', (_req, res) => res.json({ ok: true }));
  registerMemberRoutes(app, db);
  app.use(express.static(path.join(root, 'client', 'dist')));
  app.get('/', (_req, res) => res.sendFile(path.join(root, 'client', 'index.html')));
  return app;
}

const isMain = process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url);
if (isMain) {
  const port = Number(process.env.PORT || 3100);
  const dbPath = process.env.DB_PATH || path.join(root, 'data', 'members.db');
  const db = createDb(dbPath);
  const server = createApp(db).listen(port, '127.0.0.1', () => {
    console.log(JSON.stringify({ listening: `http://127.0.0.1:${port}`, dbPath }));
  });
  const shutdown = () => {
    server.close(() => { db.close(); process.exit(0); });
    setTimeout(() => process.exit(0), 2000).unref();
  };
  process.on('SIGTERM', shutdown);
  process.on('SIGINT', shutdown);
}
