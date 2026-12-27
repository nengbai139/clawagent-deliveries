'use strict';

/**
 * 用户轨迹 API 服务端 —— 参考解。
 *
 * 接口契约见 requirements/brief.md：
 *   GET  /health
 *   POST /api/events                 (Bearer 鉴权，按 eventId 幂等)
 *   GET  /api/trajectory/:userId     (Bearer 鉴权，分页 + 每用户每分钟 10 次限流)
 */

const crypto = require('node:crypto');
const express = require('express');
const { openDatabase, rowToEvent } = require('./db');

const DEFAULT_API_TOKEN = 'dev-token';
const DEFAULT_RATE_LIMIT_MAX = 10;
const DEFAULT_RATE_LIMIT_WINDOW_MS = 60_000;
const DEFAULT_PAGE_SIZE = 20;
const MAX_PAGE_SIZE = 100;
const MAX_PAGE = 1_000_000;

function positiveIntFromEnv(name, fallback) {
  const raw = process.env[name];
  if (raw === undefined || raw === '') return fallback;
  const parsed = Number(raw);
  return Number.isInteger(parsed) && parsed > 0 ? parsed : fallback;
}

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

function parseBoundedInt(value, fallback, min, max) {
  if (value === undefined || value === '') return fallback;
  if (typeof value !== 'string' || !/^\d+$/.test(value)) return null;
  const parsed = Number(value);
  if (!Number.isInteger(parsed) || parsed < min || parsed > max) return null;
  return parsed;
}

function parsePagination(query) {
  const fields = [];
  const page = parseBoundedInt(query.page, 1, 1, MAX_PAGE);
  if (page === null) fields.push('page');
  const pageSize = parseBoundedInt(query.pageSize, DEFAULT_PAGE_SIZE, 1, MAX_PAGE_SIZE);
  if (pageSize === null) fields.push('pageSize');
  if (fields.length > 0) return { ok: false, fields };
  return { ok: true, page, pageSize };
}

function createRateLimiter({ max, windowMs }) {
  const buckets = new Map();

  return function consume(key) {
    const now = Date.now();
    const windowStart = now - windowMs;
    const recent = (buckets.get(key) || []).filter((ts) => ts > windowStart);
    if (recent.length >= max) {
      buckets.set(key, recent);
      const retryAfterSeconds = Math.max(1, Math.ceil((recent[0] + windowMs - now) / 1000));
      return { allowed: false, retryAfterSeconds };
    }
    recent.push(now);
    buckets.set(key, recent);
    return { allowed: true, retryAfterSeconds: 0 };
  };
}

function createApp({
  db,
  apiToken = DEFAULT_API_TOKEN,
  rateLimitMax = DEFAULT_RATE_LIMIT_MAX,
  rateLimitWindowMs = DEFAULT_RATE_LIMIT_WINDOW_MS,
}) {
  const app = express();
  app.disable('x-powered-by');
  app.use(allowCors);
  app.use(express.json({ limit: '64kb' }));

  const consumeRateLimit = createRateLimiter({ max: rateLimitMax, windowMs: rateLimitWindowMs });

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
    const { eventId, userId, eventType, timestamp } = validated;

    const existing = db.get('SELECT * FROM events WHERE event_id = ?', [eventId]);
    if (existing) {
      const samePayload = existing.user_id === userId
        && existing.event_type === eventType
        && existing.timestamp === timestamp;
      if (!samePayload) {
        return res.status(409).json({
          error: { code: 'idempotency_conflict', message: 'eventId already exists with a different payload' },
        });
      }
      return res.status(200).json({ event: rowToEvent(existing), idempotent: true });
    }

    const receivedAt = new Date().toISOString();
    db.run(
      'INSERT INTO events (event_id, user_id, event_type, timestamp, received_at) VALUES (?, ?, ?, ?, ?)',
      [eventId, userId, eventType, timestamp, receivedAt],
    );
    const created = db.get('SELECT * FROM events WHERE event_id = ?', [eventId]);
    return res.status(201).json({ event: rowToEvent(created), idempotent: false });
  });

  app.get('/api/trajectory/:userId', requireAuth, (req, res) => {
    const userId = req.params.userId;
    const limit = consumeRateLimit(userId);
    if (!limit.allowed) {
      res.set('Retry-After', String(limit.retryAfterSeconds));
      return res.status(429).json({
        error: {
          code: 'rate_limited',
          message: 'too many trajectory queries for this user',
          retryAfterSeconds: limit.retryAfterSeconds,
        },
      });
    }

    const pagination = parsePagination(req.query);
    if (!pagination.ok) {
      return res.status(400).json({
        error: {
          code: 'validation_error',
          fields: pagination.fields,
          message: 'invalid pagination parameters',
        },
      });
    }

    const { page, pageSize } = pagination;
    const total = Number(
      db.get('SELECT COUNT(*) AS total FROM events WHERE user_id = ?', [userId]).total,
    );
    const offset = (page - 1) * pageSize;
    const rows = db.all(
      'SELECT * FROM events WHERE user_id = ? ORDER BY timestamp DESC, event_id ASC LIMIT ? OFFSET ?',
      [userId, pageSize, offset],
    );
    const totalPages = total === 0 ? 0 : Math.ceil(total / pageSize);

    return res.json({
      userId,
      items: rows.map(rowToEvent),
      pagination: {
        page,
        pageSize,
        total,
        totalPages,
        hasNext: page * pageSize < total,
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
    rateLimitMax: positiveIntFromEnv('RATE_LIMIT_MAX', DEFAULT_RATE_LIMIT_MAX),
    rateLimitWindowMs: positiveIntFromEnv('RATE_LIMIT_WINDOW_MS', DEFAULT_RATE_LIMIT_WINDOW_MS),
  });
  const port = positiveIntFromEnv('PORT', 3000);
  const host = process.env.HOST || '127.0.0.1';
  const server = app.listen(port, host, () => {
    console.log(`trajectory server (solution) listening on http://${host}:${port}`);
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

module.exports = { createApp, validateEventBody, parsePagination, createRateLimiter };