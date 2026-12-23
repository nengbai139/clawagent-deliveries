import express from 'express';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

export const STATUSES = Object.freeze(['planned', 'in_progress', 'done']);

const PUBLIC_SESSION_FIELDS = ['id', 'title', 'owner', 'status', 'updated_at'];
const PUBLIC_TRACK_FIELDS = ['track_id', 'session_id', 'title', 'status', 'duration_min', 'created_at'];

function intFromEnv(raw, fallback, { min = 0, max = Number.MAX_SAFE_INTEGER } = {}) {
  const value = Number(raw);
  if (raw === undefined || raw === '' || !Number.isInteger(value) || value < min || value > max) {
    return fallback;
  }
  return value;
}

export function loadConfig(env = process.env) {
  return {
    port: intFromEnv(env.PORT, 4000, { min: 1, max: 65535 }),
    host: env.HOST || '127.0.0.1',
    seedDir: path.resolve(__dirname, env.SEED_DIR || 'seed'),
    maxTitleLength: intFromEnv(env.MAX_TITLE_LENGTH, 80, { min: 1, max: 500 }),
    maxDurationMin: intFromEnv(env.MAX_DURATION_MIN, 600, { min: 0, max: 100000 }),
    version: env.APP_VERSION || '1.0.0',
    distDir: path.join(__dirname, 'dist'),
  };
}

function readJsonArray(filePath, label) {
  let raw;
  try {
    raw = fs.readFileSync(filePath, 'utf8');
  } catch (err) {
    throw new Error(`cannot read ${label} at ${filePath}: ${err.message}`);
  }
  let parsed;
  try {
    parsed = JSON.parse(raw);
  } catch (err) {
    throw new Error(`invalid JSON in ${label}: ${err.message}`);
  }
  if (!Array.isArray(parsed)) {
    throw new Error(`${label} must be a JSON array`);
  }
  return parsed;
}

function nonEmptyString(value) {
  return typeof value === 'string' && value.trim().length > 0;
}

export function loadSeed(seedDir) {
  const sessions = readJsonArray(path.join(seedDir, 'sessions.json'), 'sessions.json');
  const tracks = readJsonArray(path.join(seedDir, 'tracks.json'), 'tracks.json');

  const sessionIds = new Set();
  sessions.forEach((session, index) => {
    if (!Number.isInteger(session?.id) || session.id <= 0) {
      throw new Error(`sessions.json[${index}].id must be a positive integer`);
    }
    if (sessionIds.has(session.id)) {
      throw new Error(`sessions.json has duplicate id ${session.id}`);
    }
    if (!nonEmptyString(session.title) || !nonEmptyString(session.owner)) {
      throw new Error(`sessions.json[${index}] is missing title/owner`);
    }
    if (!STATUSES.includes(session.status)) {
      throw new Error(`sessions.json[${index}] has invalid status`);
    }
    sessionIds.add(session.id);
  });

  const trackIds = new Set();
  tracks.forEach((track, index) => {
    if (!Number.isInteger(track?.track_id) || track.track_id <= 0) {
      throw new Error(`tracks.json[${index}].track_id must be a positive integer`);
    }
    if (trackIds.has(track.track_id)) {
      throw new Error(`tracks.json has duplicate track_id ${track.track_id}`);
    }
    if (!sessionIds.has(track.session_id)) {
      throw new Error(`tracks.json[${index}] references unknown session_id ${track.session_id}`);
    }
    if (!nonEmptyString(track.title) || !STATUSES.includes(track.status)) {
      throw new Error(`tracks.json[${index}] is missing title or has invalid status`);
    }
    if (!Number.isInteger(track.duration_min) || track.duration_min < 0) {
      throw new Error(`tracks.json[${index}].duration_min must be a non-negative integer`);
    }
    trackIds.add(track.track_id);
  });

  return { sessions, tracks };
}

function project(record, fields) {
  const out = {};
  for (const field of fields) {
    out[field] = record[field];
  }
  return out;
}

export function createApp(config = loadConfig(), seed = loadSeed(config.seedDir)) {
  const app = express();
  const sessions = seed.sessions.map((s) => project(s, PUBLIC_SESSION_FIELDS));
  const tracks = seed.tracks.map((t) => project(t, PUBLIC_TRACK_FIELDS));
  let nextTrackId = tracks.reduce((max, t) => Math.max(max, t.track_id), 0) + 1;
  const startedAt = Date.now();

  app.disable('x-powered-by');
  app.use(express.json({ limit: '16kb' }));

  app.locals.state = {
    getSessions: () => sessions,
    getTracks: () => tracks,
  };

  app.get('/api/health', (req, res) => {
    res.status(200).json({
      status: 'ok',
      service: 'cross-device-session-board',
      version: config.version,
      uptime_s: Number(((Date.now() - startedAt) / 1000).toFixed(3)),
    });
  });

  app.get('/api/sessions', (req, res) => {
    const items = [...sessions].sort((a, b) => a.id - b.id);
    res.status(200).json({ items, total: items.length });
  });

  app.get('/api/sessions/:id', (req, res) => {
    if (!/^\d+$/.test(req.params.id)) {
      return res.status(400).json({ error: { code: 'invalid_id', message: 'session id must be an integer' } });
    }
    const id = Number(req.params.id);
    const session = sessions.find((s) => s.id === id);
    if (!session) {
      return res.status(404).json({ error: { code: 'session_not_found', message: `session ${id} not found` } });
    }
    return res.status(200).json(session);
  });

  app.get('/api/tracks', (req, res) => {
    let items = [...tracks];
    if (req.query.session_id !== undefined) {
      if (!/^\d+$/.test(String(req.query.session_id))) {
        return res.status(400).json({
          error: { code: 'validation_error', fields: { session_id: 'must be a positive integer' } },
        });
      }
      const sessionId = Number(req.query.session_id);
      if (!sessions.some((s) => s.id === sessionId)) {
        return res.status(404).json({
          error: { code: 'session_not_found', message: `session ${sessionId} not found` },
        });
      }
      items = items.filter((t) => t.session_id === sessionId);
    }
    items.sort((a, b) => a.track_id - b.track_id);
    return res.status(200).json({ items, total: items.length });
  });

  app.get('/api/tracks/:id', (req, res) => {
    if (!/^\d+$/.test(req.params.id)) {
      return res.status(400).json({ error: { code: 'invalid_id', message: 'track id must be an integer' } });
    }
    const id = Number(req.params.id);
    const track = tracks.find((t) => t.track_id === id);
    if (!track) {
      return res.status(404).json({ error: { code: 'track_not_found', message: `track ${id} not found` } });
    }
    return res.status(200).json(track);
  });

  app.post('/api/tracks', (req, res) => {
    const body = req.body;
    if (body === null || typeof body !== 'object' || Array.isArray(body)) {
      return res.status(400).json({
        error: { code: 'invalid_json', message: 'request body must be a JSON object' },
      });
    }

    const fields = {};
    if (!Number.isInteger(body.session_id) || body.session_id <= 0) {
      fields.session_id = 'must be a positive integer';
    }
    if (typeof body.title !== 'string' || body.title.trim().length === 0) {
      fields.title = 'must be a non-empty string';
    } else if (body.title.trim().length > config.maxTitleLength) {
      fields.title = `must be at most ${config.maxTitleLength} characters`;
    }
    const status = body.status === undefined ? 'planned' : body.status;
    if (!STATUSES.includes(status)) {
      fields.status = `must be one of ${STATUSES.join(', ')}`;
    }
    const duration = body.duration_min === undefined ? 0 : body.duration_min;
    if (!Number.isInteger(duration) || duration < 0 || duration > config.maxDurationMin) {
      fields.duration_min = `must be an integer between 0 and ${config.maxDurationMin}`;
    }

    if (Object.keys(fields).length > 0) {
      return res.status(400).json({ error: { code: 'validation_error', fields } });
    }

    if (!sessions.some((s) => s.id === body.session_id)) {
      return res.status(404).json({
        error: { code: 'session_not_found', message: `session ${body.session_id} not found` },
      });
    }

    const track = {
      track_id: nextTrackId,
      session_id: body.session_id,
      title: body.title.trim(),
      status,
      duration_min: duration,
      created_at: new Date().toISOString(),
    };
    nextTrackId += 1;
    tracks.push(track);
    res.status(201).location(`/api/tracks/${track.track_id}`).json(track);
    return undefined;
  });

  const indexFile = path.join(config.distDir, 'index.html');
  if (fs.existsSync(config.distDir)) {
    app.use(express.static(config.distDir, { index: false }));
  }

  app.use('/api', (req, res) => {
    res.status(404).json({ error: { code: 'not_found', message: `${req.method} ${req.originalUrl} not found` } });
  });

  app.get('*', (req, res) => {
    if (fs.existsSync(indexFile)) {
      return res.sendFile(indexFile);
    }
    return res.status(503).json({
      error: { code: 'web_bundle_missing', message: 'run npm run build, or use npm run dev' },
    });
  });

  // eslint-disable-next-line no-unused-vars
  app.use((err, req, res, next) => {
    if (err?.type === 'entity.parse.failed') {
      return res.status(400).json({ error: { code: 'invalid_json', message: 'malformed JSON body' } });
    }
    if (err?.type === 'entity.too.large') {
      return res.status(413).json({ error: { code: 'payload_too_large', message: 'body exceeds 16kb' } });
    }
    console.error('[server] unhandled error:', err);
    return res.status(500).json({ error: { code: 'internal_error', message: 'internal server error' } });
  });

  return app;
}

export function startServer(env = process.env) {
  const config = loadConfig(env);
  const seed = loadSeed(config.seedDir);
  const app = createApp(config, seed);
  const server = app.listen(config.port, config.host, () => {
    console.log(`listening on http://${config.host}:${config.port} (seed=${config.seedDir})`);
  });
  const shutdown = () => server.close(() => process.exit(0));
  process.on('SIGTERM', shutdown);
  process.on('SIGINT', shutdown);
  return server;
}

const isDirectRun = process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href;
if (isDirectRun) {
  try {
    startServer();
  } catch (err) {
    console.error(`[server] startup failed: ${err.message}`);
    process.exit(1);
  }
}
