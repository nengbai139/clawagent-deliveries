// Alternative correct implementation: class-based store + Express Router.
// Implements the public contract in TASK.md independently of reference/server.js.
import express from 'express';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const ALLOWED_STATUS = ['planned', 'in_progress', 'done'];

function readPositiveInt(value, fallback, min, max) {
  const n = Number(value);
  if (value === undefined || value === null || value === '') return fallback;
  if (!Number.isInteger(n) || n < min || n > max) return fallback;
  return n;
}

export function buildConfig(env = process.env) {
  return {
    host: env.HOST ?? '127.0.0.1',
    port: readPositiveInt(env.PORT, 4000, 1, 65535),
    seedDir: path.resolve(here, env.SEED_DIR ?? 'seed'),
    maxTitle: readPositiveInt(env.MAX_TITLE_LENGTH, 80, 1, 500),
    maxDuration: readPositiveInt(env.MAX_DURATION_MIN, 600, 0, 100000),
    appVersion: env.APP_VERSION ?? '1.0.0',
    staticDir: path.join(here, 'dist'),
  };
}

function readSeedFile(seedDir, filename) {
  const full = path.join(seedDir, filename);
  const data = JSON.parse(fs.readFileSync(full, 'utf8'));
  if (!Array.isArray(data)) throw new Error(`${filename} must contain an array`);
  return data;
}

class BoardStore {
  constructor(seedDir, maxTitle, maxDuration) {
    this.maxTitle = maxTitle;
    this.maxDuration = maxDuration;
    const rawSessions = readSeedFile(seedDir, 'sessions.json');
    const rawTracks = readSeedFile(seedDir, 'tracks.json');
    this.sessions = new Map();
    for (const s of rawSessions) {
      if (!Number.isInteger(s?.id) || s.id < 1) throw new Error('invalid session id in seed');
      if (this.sessions.has(s.id)) throw new Error(`duplicate session id ${s.id}`);
      this.sessions.set(s.id, {
        id: s.id,
        title: s.title,
        owner: s.owner,
        status: s.status,
        updated_at: s.updated_at,
      });
    }
    this.tracks = new Map();
    for (const t of rawTracks) {
      if (!Number.isInteger(t?.track_id) || this.tracks.has(t.track_id)) {
        throw new Error('invalid or duplicate track_id in seed');
      }
      if (!this.sessions.has(t.session_id)) throw new Error(`track ${t.track_id} references unknown session`);
      this.tracks.set(t.track_id, {
        track_id: t.track_id,
        session_id: t.session_id,
        title: t.title,
        status: t.status,
        duration_min: t.duration_min,
        created_at: t.created_at,
      });
    }
    let maxId = 0;
    for (const id of this.tracks.keys()) maxId = Math.max(maxId, id);
    this.nextTrackId = maxId + 1;
  }

  listSessions() {
    return [...this.sessions.values()].sort((a, b) => a.id - b.id);
  }

  findSession(id) {
    return this.sessions.get(id) || null;
  }

  listTracks(sessionId = null) {
    const list = [...this.tracks.values()];
    const filtered = sessionId === null ? list : list.filter((t) => t.session_id === sessionId);
    return filtered.sort((a, b) => a.track_id - b.track_id);
  }

  findTrack(id) {
    return this.tracks.get(id) || null;
  }

  validate(payload) {
    if (payload === null || typeof payload !== 'object' || Array.isArray(payload)) {
      return { badBody: true, fields: {} };
    }
    const fields = {};
    if (!Number.isInteger(payload.session_id) || payload.session_id <= 0) {
      fields.session_id = 'positive integer required';
    }
    if (typeof payload.title !== 'string' || payload.title.trim().length === 0) {
      fields.title = 'non-empty string required';
    } else if (payload.title.trim().length > this.maxTitle) {
      fields.title = `max length is ${this.maxTitle}`;
    }
    const status = payload.status === undefined ? 'planned' : payload.status;
    if (!ALLOWED_STATUS.includes(status)) fields.status = `one of ${ALLOWED_STATUS.join('|')}`;
    const duration = payload.duration_min === undefined ? 0 : payload.duration_min;
    if (!Number.isInteger(duration) || duration < 0 || duration > this.maxDuration) {
      fields.duration_min = `integer in [0, ${this.maxDuration}]`;
    }
    if (Object.keys(fields).length > 0) return { badBody: false, fields };
    return { badBody: false, fields: {}, value: { session_id: payload.session_id, title: payload.title.trim(), status, duration_min: duration } };
  }

  createTrack(payload) {
    const result = this.validate(payload);
    if (result.badBody) return { error: { status: 400, code: 'invalid_json', message: 'body must be a JSON object' } };
    if (Object.keys(result.fields).length > 0) {
      return { error: { status: 400, code: 'validation_error', message: 'invalid fields', fields: result.fields } };
    }
    if (!this.sessions.has(result.value.session_id)) {
      return { error: { status: 404, code: 'session_not_found', message: 'session not found' } };
    }
    const record = {
      track_id: this.nextTrackId,
      session_id: result.value.session_id,
      title: result.value.title,
      status: result.value.status,
      duration_min: result.value.duration_min,
      created_at: new Date().toISOString(),
    };
    this.nextTrackId += 1;
    this.tracks.set(record.track_id, record);
    return { track: record };
  }
}

function fail(res, err) {
  const body = { error: { code: err.code, message: err.message } };
  if (err.fields) body.error.fields = err.fields;
  return res.status(err.status).json(body);
}

export function buildApp(config = buildConfig(), store = new BoardStore(config.seedDir, config.maxTitle, config.maxDuration)) {
  const app = express();
  const bootTime = Date.now();
  app.disable('x-powered-by');
  app.use(express.json({ limit: '16kb' }));

  const api = express.Router();

  api.get('/health', (req, res) => {
    res.json({
      status: 'ok',
      service: 'cross-device-session-board',
      version: config.appVersion,
      uptime_s: Math.round(((Date.now() - bootTime) / 1000) * 1000) / 1000,
    });
  });

  api.get('/sessions', (req, res) => {
    const items = store.listSessions();
    res.json({ items, total: items.length });
  });

  api.get('/sessions/:id', (req, res) => {
    if (!/^[1-9]\d*$/.test(req.params.id)) return fail(res, { status: 400, code: 'invalid_id', message: 'bad id' });
    const session = store.findSession(Number(req.params.id));
    if (!session) return fail(res, { status: 404, code: 'session_not_found', message: 'session not found' });
    return res.json(session);
  });

  api.get('/tracks', (req, res) => {
    const raw = req.query.session_id;
    if (raw === undefined) {
      const items = store.listTracks();
      return res.json({ items, total: items.length });
    }
    if (typeof raw !== 'string' || !/^[1-9]\d*$/.test(raw)) {
      return fail(res, {
        status: 400,
        code: 'validation_error',
        message: 'invalid query',
        fields: { session_id: 'positive integer required' },
      });
    }
    const sessionId = Number(raw);
    if (!store.findSession(sessionId)) {
      return fail(res, { status: 404, code: 'session_not_found', message: 'session not found' });
    }
    const items = store.listTracks(sessionId);
    return res.json({ items, total: items.length });
  });

  api.get('/tracks/:id', (req, res) => {
    if (!/^[1-9]\d*$/.test(req.params.id)) return fail(res, { status: 400, code: 'invalid_id', message: 'bad id' });
    const track = store.findTrack(Number(req.params.id));
    if (!track) return fail(res, { status: 404, code: 'track_not_found', message: 'track not found' });
    return res.json(track);
  });

  api.post('/tracks', (req, res) => {
    const outcome = store.createTrack(req.body);
    if (outcome.error) return fail(res, outcome.error);
    res.status(201).set('Location', `/api/tracks/${outcome.track.track_id}`).json(outcome.track);
    return undefined;
  });

  api.use((req, res) => {
    fail(res, { status: 404, code: 'not_found', message: 'route not found' });
  });

  app.use('/api', api);

  if (fs.existsSync(config.staticDir)) {
    app.use(express.static(config.staticDir, { index: false }));
  }

  app.use((req, res, next) => {
    if (req.method !== 'GET') return next();
    const indexHtml = path.join(config.staticDir, 'index.html');
    if (fs.existsSync(indexHtml)) return res.sendFile(indexHtml);
    return fail(res, { status: 503, code: 'web_bundle_missing', message: 'run npm run build' });
  });

  // eslint-disable-next-line no-unused-vars
  app.use((err, req, res, next) => {
    if (err?.type === 'entity.parse.failed') {
      return fail(res, { status: 400, code: 'invalid_json', message: 'malformed JSON' });
    }
    if (err?.type === 'entity.too.large') {
      return fail(res, { status: 413, code: 'payload_too_large', message: 'body too large' });
    }
    console.error('[alt-server] unexpected:', err);
    return fail(res, { status: 500, code: 'internal_error', message: 'internal error' });
  });

  return app;
}

export function run(env = process.env) {
  const config = buildConfig(env);
  const store = new BoardStore(config.seedDir, config.maxTitle, config.maxDuration);
  const app = buildApp(config, store);
  const server = app.listen(config.port, config.host, () => {
    console.log(`alt server ready at http://${config.host}:${config.port}`);
  });
  const close = () => server.close(() => process.exit(0));
  process.on('SIGTERM', close);
  process.on('SIGINT', close);
  return server;
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try {
    run();
  } catch (err) {
    console.error(`[alt-server] failed: ${err.message}`);
    process.exit(1);
  }
}
