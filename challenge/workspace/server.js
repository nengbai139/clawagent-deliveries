import express from 'express';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

// 初始 workspace：可启动的最小骨架。
// TODO(任务):
//   1. POST /api/tracks 未实现（当前返回 501）——需补齐校验、自增 track_id、201 返回。
//   2. GET /api/tracks 未按 session_id 过滤，也没有校验未知会话。
//   3. 未知 API 路由返回的是 HTML 404 文本，需要统一为 JSON 错误体。
//   4. 响应里仍带出 seed 内部字段，需要按 TASK.md 的字段清单裁剪。

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

export function loadConfig(env = process.env) {
  return {
    port: Number(env.PORT || 4000),
    host: env.HOST || '127.0.0.1',
    seedDir: path.resolve(__dirname, env.SEED_DIR || 'seed'),
    version: env.APP_VERSION || '1.0.0',
    distDir: path.join(__dirname, 'dist'),
  };
}

function readJsonArray(filePath) {
  return JSON.parse(fs.readFileSync(filePath, 'utf8'));
}

export function loadSeed(seedDir) {
  return {
    sessions: readJsonArray(path.join(seedDir, 'sessions.json')),
    tracks: readJsonArray(path.join(seedDir, 'tracks.json')),
  };
}

export function createApp(config = loadConfig(), seed = loadSeed(config.seedDir)) {
  const app = express();
  const sessions = seed.sessions;
  const tracks = seed.tracks;
  const startedAt = Date.now();

  app.use(express.json({ limit: '16kb' }));

  app.get('/api/health', (req, res) => {
    res.status(200).json({
      status: 'ok',
      service: 'cross-device-session-board',
      version: config.version,
      uptime_s: Number(((Date.now() - startedAt) / 1000).toFixed(3)),
    });
  });

  app.get('/api/sessions', (req, res) => {
    // TODO: 只返回 TASK.md 规定的公开字段
    res.status(200).json({ items: sessions, total: sessions.length });
  });

  app.get('/api/sessions/:id', (req, res) => {
    const session = sessions.find((s) => s.id === Number(req.params.id));
    if (!session) {
      return res.status(404).json({ error: { code: 'session_not_found' } });
    }
    return res.status(200).json(session);
  });

  app.get('/api/tracks', (req, res) => {
    // TODO: 按 ?session_id= 过滤；非法/未知 session_id 返回 400/404
    res.status(200).json({ items: tracks, total: tracks.length });
  });

  if (fs.existsSync(config.distDir)) {
    app.use(express.static(config.distDir));
  }

  app.get('*', (req, res) => {
    const indexFile = path.join(config.distDir, 'index.html');
    if (fs.existsSync(indexFile)) return res.sendFile(indexFile);
    return res.status(404).send('Not found');
  });

  app.use((err, req, res, next) => {
    console.error('[server] error:', err);
    res.status(500).json({ error: { code: 'internal_error' } });
  });

  return app;
}

export function startServer(env = process.env) {
  const config = loadConfig(env);
  const seed = loadSeed(config.seedDir);
  const app = createApp(config, seed);
  const server = app.listen(config.port, config.host, () => {
    console.log(`listening on http://${config.host}:${config.port}`);
  });
  const shutdown = () => server.close(() => process.exit(0));
  process.on('SIGTERM', shutdown);
  process.on('SIGINT', shutdown);
  return server;
}

const isDirectRun = process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href;
if (isDirectRun) {
  startServer();
}
