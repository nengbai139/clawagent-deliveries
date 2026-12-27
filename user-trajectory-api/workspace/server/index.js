'use strict';

/**
 * 用户轨迹 API 服务端 —— 初始 workspace（含缺口，待答题者补齐）。
 *
 * 已具备：
 *   - Express 路由骨架、SQLite 连接（db.js）
 *   - Bearer Token 鉴权（API_TOKEN，默认 dev-token）
 *   - POST /api/events 基础校验与写入
 *   - GET /api/trajectory/:userId 基础查询
 *
 * 待补齐（见 requirements/brief.md）：
 *   - TODO(idempotency): 同一 eventId 重复上报应幂等（200 + idempotent=true），不新增记录
 *   - TODO(pagination): page / pageSize 校验（1..100）与分页元数据
 *   - TODO(rate-limit): 每用户每 60 秒最多 10 次轨迹查询，第 11 次返回 429
 */

const crypto = require('node:crypto');
const express = require('express');
const { openDatabase, rowToEvent } = require('./db');

const DEFAULT_API_TOKEN = 'dev-token';

function safeEqual(a, b) {
  const left = Buffer.from(String(a));
  const right = Buffer.from(String(b));
  if (left.length !== right.length) return false;
  return crypto.timingSafeEqual(left, right);
}

function allowCors(req, res, next) {
  res.set('Access-Control-Allow-Origin', '*');
  res.set('Access-Control-Allow-Methods', 'GET,POST,OPTIONS');
  res.set('Access-Control-Allow-Headers', 'Content-Type,Authorization');
  if (req.method === 'OPTIONS') return res.status(204).end();
  return next();
}

function validateEventBody(body) {
  if (!body || typeof body !== 'object' || Array.isArray(body)) return { fields: ['body'] };
  const fields = [];
  for (const key of ['userId', 'eventType', 'timestamp']) {
    if (typeof body[key] !== 'string' || body[key].trim() === '') fields.push(key);
  }
  if (body.eventId !== undefined && (typeof body.eventId !== 'string' || body.eventId.trim() === '')) {
    fields.push('eventId');
  }
  let normalizedTimestamp = null;
  if (!fields.includes('timestamp')) {
    const parsed = new Date(body.timestamp);
    if (Number.isNaN(parsed.getTime())) fields.push('timestamp');
    else normalizedTimestamp = parsed.toISOString();
  }
  if (fields.length > 0) return { fields: [...new Set(fields)] };
  return {
    ok: true,
    eventId: body.eventId === undefined ? crypto.randomUUID() : body.eventId.trim(),
    userId: body.userId.trim(),
    eventType: body.eventType.trim(),
    timestamp: normalizedTimestamp,
  };
}

function createApp({ db, apiToken = DEFAULT_API_TOKEN }) {
  const app = express();
  app.disable('x-powered-by');
  app.use(allowCors);
  app.use(express.json({ limit: '64kb' }));

  const requireAuth = (req, res, next) => {
    const header = req.headers.authorization;
    const match = typeof header === 'string' ? /^Bearer\s+(.+)$/i.exec(header.trim()) : null;
    if (!match || !safeEqual(match[1], apiToken)) {
      return res.status(401).json({
        error: { code: 'unauthorized', message: 'missing or invalid bearer token' },
      });
    }
    return next();
  };

  app.get('/health', (req, res) => res.json({ status: 'ok' }));

  app.post('/api/events', requireAuth, (req, res) => {
    const validated = validateEventBody(req.body);
    if (!validated.ok) {
      return res.status(400).json({
        error: { code: 'validation_error', fields: validated.fields, message: 'invalid event payload' },
      });
    }

    // TODO(idempotency): 先按 eventId 查重；重复且载荷相同返回 200 + idempotent=true，
    // 载荷不同返回 409 idempotency_conflict。当前实现直接覆盖写入。
    const receivedAt = new Date().toISOString();
    db.run('INSERT OR REPLACE INTO events (event_id, user_id, event_type, timestamp, received_at) VALUES (?, ?, ?, ?, ?)', [
      validated.eventId,
      validated.userId,
      validated.eventType,
      validated.timestamp,
      receivedAt,
    ]);
    const created = db.get('SELECT * FROM events WHERE event_id = ?', [validated.eventId]);
    return res.status(201).json({ event: rowToEvent(created), idempotent: false });
  });

  app.get('/api/trajectory/:userId', requireAuth, (req, res) => {
    const userId = req.params.userId;

    // TODO(rate-limit): 每用户每 60 秒最多 10 次查询，超限返回 429 + Retry-After。
    // TODO(pagination): 校验 page >= 1 与 1 <= pageSize <= 100，非法返回 400 validation_error。
    // 当前实现忽略 page/pageSize，一次性返回该用户全部事件。
    const rows = db.all(
      'SELECT * FROM events WHERE user_id = ? ORDER BY timestamp DESC, event_id ASC',
      [userId],
    );
    const items = rows.map(rowToEvent);
    return res.json({
      userId,
      items,
      pagination: {
        page: 1,
        pageSize: items.length,
        total: items.length,
        totalPages: items.length > 0 ? 1 : 0,
        hasNext: false,
      },
    });
  });

  app.use((req, res) => {
    res.status(404).json({ error: { code: 'not_found', message: 'route not found' } });
  });

  // eslint-disable-next-line no-unused-vars
  app.use((err, req, res, next) => {
    if (err && err.type === 'entity.parse.failed') {
      return res.status(400).json({ error: { code: 'invalid_json', message: 'request body is not valid JSON' } });
    }
    console.error(err);
    return res.status(500).json({ error: { code: 'internal_error', message: 'internal server error' } });
  });

  return app;
}

async function main() {
  const database = await openDatabase();
  const app = createApp({
    db: database,
    apiToken: process.env.API_TOKEN || DEFAULT_API_TOKEN,
  });
  const port = Number(process.env.PORT || 3000);
  const host = process.env.HOST || '127.0.0.1';
  const server = app.listen(port, host, () => {
    console.log(`trajectory server (workspace skeleton) listening on http://${host}:${port}`);
  });
  const shutdown = () => server.close(() => {
    database.close();
    process.exit(0);
  });
  process.on('SIGTERM', shutdown);
  process.on('SIGINT', shutdown);
}

if (require.main === module) {
  main().catch((err) => {
    console.error(err);
    process.exit(1);
  });
}

module.exports = { createApp, validateEventBody };