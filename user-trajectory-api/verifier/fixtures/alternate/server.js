'use strict';

/**
 * Verifier 夹具：另一份独立正确实现（仅用于验收标准 4 的「不同正确实现均通过」）。
 * 故意不使用 Express / SQLite，仅用 Node 内置 http + 内存 Map，
 * 证明 verifier 断言面向 requirements/brief.md 的 API 契约而非参考解内部实现。
 */

const crypto = require('node:crypto');
const http = require('node:http');

const API_TOKEN = process.env.API_TOKEN || 'dev-token';
const RATE_LIMIT_MAX = Number(process.env.RATE_LIMIT_MAX || 10);
const RATE_LIMIT_WINDOW_MS = Number(process.env.RATE_LIMIT_WINDOW_MS || 60000);
const PORT = Number(process.env.PORT || 3000);
const HOST = process.env.HOST || '127.0.0.1';

const events = new Map(); // eventId -> event
const rateBuckets = new Map(); // userId -> number[]

function safeEqual(a, b) {
  const x = Buffer.from(String(a));
  const y = Buffer.from(String(b));
  if (x.length !== y.length) return false;
  return crypto.timingSafeEqual(x, y);
}

function sendJson(res, status, payload, extraHeaders = {}) {
  const body = JSON.stringify(payload);
  res.writeHead(status, {
    'Content-Type': 'application/json; charset=utf-8',
    'Content-Length': Buffer.byteLength(body),
    'Access-Control-Allow-Origin': '*',
    ...extraHeaders,
  });
  res.end(body);
}

function validateEvent(body) {
  if (!body || typeof body !== 'object' || Array.isArray(body)) return { fields: ['body'] };
  const fields = [];
  for (const key of ['userId', 'eventType', 'timestamp']) {
    if (typeof body[key] !== 'string' || body[key].trim() === '') fields.push(key);
  }
  if (body.eventId !== undefined && (typeof body.eventId !== 'string' || body.eventId.trim() === '')) {
    fields.push('eventId');
  }
  let timestamp = null;
  if (!fields.includes('timestamp')) {
    const parsed = new Date(body.timestamp);
    if (Number.isNaN(parsed.getTime())) fields.push('timestamp');
    else timestamp = parsed.toISOString();
  }
  if (fields.length > 0) return { fields: [...new Set(fields)] };
  return {
    ok: true,
    eventId: body.eventId === undefined ? crypto.randomUUID() : body.eventId.trim(),
    userId: body.userId.trim(),
    eventType: body.eventType.trim(),
    timestamp,
  };
}

function parsePagination(searchParams) {
  const fields = [];
  function read(name, fallback, min, max) {
    const raw = searchParams.get(name);
    if (raw === null || raw === '') return fallback;
    if (!/^\d+$/.test(raw)) return null;
    const value = Number(raw);
    if (!Number.isInteger(value) || value < min || value > max) return null;
    return value;
  }
  const page = read('page', 1, 1, 1000000);
  if (page === null) fields.push('page');
  const pageSize = read('pageSize', 20, 1, 100);
  if (pageSize === null) fields.push('pageSize');
  return fields.length ? { ok: false, fields } : { ok: true, page, pageSize };
}

function consumeRateLimit(userId) {
  const now = Date.now();
  const recent = (rateBuckets.get(userId) || []).filter((ts) => ts > now - RATE_LIMIT_WINDOW_MS);
  if (recent.length >= RATE_LIMIT_MAX) {
    rateBuckets.set(userId, recent);
    return { allowed: false, retryAfterSeconds: Math.max(1, Math.ceil((recent[0] + RATE_LIMIT_WINDOW_MS - now) / 1000)) };
  }
  recent.push(now);
  rateBuckets.set(userId, recent);
  return { allowed: true, retryAfterSeconds: 0 };
}

function readJsonBody(req) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    let size = 0;
    req.on('data', (chunk) => {
      size += chunk.length;
      if (size > 64 * 1024) {
        reject(Object.assign(new Error('payload too large'), { code: 'too_large' }));
        req.destroy();
        return;
      }
      chunks.push(chunk);
    });
    req.on('end', () => {
      const raw = Buffer.concat(chunks).toString('utf8');
      if (raw.trim() === '') return resolve({});
      try {
        resolve(JSON.parse(raw));
      } catch {
        reject(Object.assign(new Error('invalid json'), { code: 'invalid_json' }));
      }
    });
    req.on('error', reject);
  });
}

function handle(req, res) {
  if (req.method === 'OPTIONS') {
    res.writeHead(204, {
      'Access-Control-Allow-Origin': '*',
      'Access-Control-Allow-Methods': 'GET,POST,OPTIONS',
      'Access-Control-Allow-Headers': 'Content-Type,Authorization',
    });
    return res.end();
  }

  const url = new URL(req.url, `http://${req.headers.host || '127.0.0.1'}`);

  if (req.method === 'GET' && url.pathname === '/health') {
    return sendJson(res, 200, { status: 'ok' });
  }

  const authMatch = /^Bearer\s+(.+)$/i.exec((req.headers.authorization || '').trim());
  if (!authMatch || !safeEqual(authMatch[1], API_TOKEN)) {
    return sendJson(res, 401, { error: { code: 'unauthorized', message: 'missing or invalid bearer token' } });
  }

  if (req.method === 'POST' && url.pathname === '/api/events') {
    return readJsonBody(req)
      .then((body) => {
        const validated = validateEvent(body);
        if (!validated.ok) {
          return sendJson(res, 400, {
            error: { code: 'validation_error', fields: validated.fields, message: 'invalid event payload' },
          });
        }
        const previous = events.get(validated.eventId);
        if (previous) {
          if (previous.userId !== validated.userId
            || previous.eventType !== validated.eventType
            || previous.timestamp !== validated.timestamp) {
            return sendJson(res, 409, {
              error: { code: 'idempotency_conflict', message: 'eventId already exists with a different payload' },
            });
          }
          return sendJson(res, 200, { event: previous, idempotent: true });
        }
        const record = {
          eventId: validated.eventId,
          userId: validated.userId,
          eventType: validated.eventType,
          timestamp: validated.timestamp,
          receivedAt: new Date().toISOString(),
        };
        events.set(record.eventId, record);
        return sendJson(res, 201, { event: record, idempotent: false });
      })
      .catch((err) => {
        if (err.code === 'invalid_json') {
          return sendJson(res, 400, { error: { code: 'invalid_json', message: 'request body is not valid JSON' } });
        }
        return sendJson(res, 413, { error: { code: 'payload_too_large', message: 'request body too large' } });
      });
  }

  const trajectoryMatch = /^\/api\/trajectory\/([^/]+)$/.exec(url.pathname);
  if (req.method === 'GET' && trajectoryMatch) {
    const userId = decodeURIComponent(trajectoryMatch[1]);
    const limit = consumeRateLimit(userId);
    if (!limit.allowed) {
      return sendJson(
        res,
        429,
        {
          error: {
            code: 'rate_limited',
            message: 'too many trajectory queries for this user',
            retryAfterSeconds: limit.retryAfterSeconds,
          },
        },
        { 'Retry-After': String(limit.retryAfterSeconds) },
      );
    }
    const pagination = parsePagination(url.searchParams);
    if (!pagination.ok) {
      return sendJson(res, 400, {
        error: { code: 'validation_error', fields: pagination.fields, message: 'invalid pagination parameters' },
      });
    }
    const all = [...events.values()]
      .filter((event) => event.userId === userId)
      .sort((a, b) => {
        if (a.timestamp === b.timestamp) return a.eventId.localeCompare(b.eventId);
        return a.timestamp < b.timestamp ? 1 : -1;
      });
    const { page, pageSize } = pagination;
    const offset = (page - 1) * pageSize;
    const items = all.slice(offset, offset + pageSize);
    const total = all.length;
    return sendJson(res, 200, {
      userId,
      items,
      pagination: {
        page,
        pageSize,
        total,
        totalPages: total === 0 ? 0 : Math.ceil(total / pageSize),
        hasNext: page * pageSize < total,
      },
    });
  }

  return sendJson(res, 404, { error: { code: 'not_found', message: 'route not found' } });
}

http.createServer((req, res) => {
  try {
    const maybePromise = handle(req, res);
    if (maybePromise && typeof maybePromise.catch === 'function') {
      maybePromise.catch((err) => {
        console.error(err);
        if (!res.headersSent) sendJson(res, 500, { error: { code: 'internal_error', message: 'internal server error' } });
      });
    }
  } catch (err) {
    console.error(err);
    if (!res.headersSent) sendJson(res, 500, { error: { code: 'internal_error', message: 'internal server error' } });
  }
}).listen(PORT, HOST, () => {
  console.log(`alternate trajectory server listening on http://${HOST}:${PORT}`);
});